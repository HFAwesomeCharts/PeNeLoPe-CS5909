# ============================================================
#
# penelope_matching.py
#
# This file is part of the PeNeLoPe project
# created for my UVM CSYS 5909 NLP Fall 2026 final project
#
# Reads in preprocessed CSV files, matches on person or
# organization name, and outputs the matched data as a CSV
#
# ChatGPT and Claude helped me a great deal with this script, 
# especially incorporating the probabilistic matching scores
# into multiple matching passes
#
# ============================================================

'''

Algorithm:

    BLOCKING: Limit target and candidate data files
    to those where the blocking fields match

    CONDITIONAL TARGET EXCLUSIONS: Limit target data files
    to those where the exclusion fields have the specified value(s)

    PASS 1 EXACT NAME MATCHING:
    Find candidates with the exact same name
    Require exact agreement on enabled exact-match attributes (currently year)

    PASS 2 FUZZY NAME MATCHING:
    (Only targets without a pass 1 match get into pass 2)
    Find candidates with sufficiently similar names
    Require exact agreement on enabled exact-match attributes

    ALL PASSES: Probabilistic matching on helper fields
    Calculate probabilistic attribute scores for every potential candidate
    on any or all of these fields, as specified:
        - city
        - zip
    
    Select candidate with the highest overall score across all types of scores

Arguments:

    INPUT_DIR	        Where the narrow CSV files live
    OUTPUT_DIR	        Where preprocessed files will go
    MATCH_PAIR          Which pair of files to match:
                            trustees        c3 trustees (targets) vs SEC board members (candidates)
                            527_committees  FEC committees (targets) vs IRS committees (candidates)
                            527_donors      FEC donors (targets) vs IRS donors (candidates)
                            pf_grants       foundation grants (targets) vs c3 orgs (candidates)
    TARGET_FILE         Override the default target file
    CANDIDATE_FILE      Override the default candidate file
    MAX_TARGETS         How many target records are matched (if not all)
    MAX_CANDIDATES      How many candidate records are matched (if not all)
    MATCH_THRESHOLD     Overall and name score the match has to meet to qualify as a match
    LENGTH_THRESHOLD    length of target/candidate must be at least this percent of length of candidate/target to match
    YEAR                Year to run (if not all)
    CREATE_SAMPLE_OUTPUT    Optional parameter to create a half-and-half sample of matched records above and below the threshold
    SAMPLE_SIZE         Size of sample (optional) (half will be above and half will be below the threshold)
    RUN_SUFFIX          Custom suffix to identify the output file

Use examples:

    python penelope_matching.py --match-pair trustees --input-dir "../data/preprocessed_csvs" --output-dir "../data/matched_csvs" --year "2020"

    python penelope_matching.py --match-pair trustees --create-sample-output --sample-size 1000 --year "2024" --run-suffix conditional_flag

        python penelope_matching.py --help 

'''

import csv
import tempfile
from pathlib import Path
import argparse
from datetime import datetime
from collections import defaultdict
from rapidfuzz import process, fuzz
from math import ceil
import random
import pgeocode
import json
from cleanco import basename

# from uszipcode import SearchEngine
from geopy.distance import geodesic
# _zip_engine = None
_nomi = None

# ============================================================
# MATCH PAIR CONFIGURATIONS
# ============================================================

# Each entry defines everything that differs between match pair types.
#
# Keys:
#   target_file         Default filename for the target (base) file
#   candidate_file      Default filename for the candidate file
#   target_name_col     Column holding the name to match in the target file
#   candidate_name_col  Column holding the name to match in the candidate file
#   target_year_col     Column holding the year in the target file
#   candidate_year_col  Column holding the year in the candidate file
#   target_attr_cols    Dict mapping internal attribute keys -> target CSV column names
#                       (used for exact and probabilistic matching)
#   candidate_attr_cols Dict mapping internal attribute keys -> candidate CSV column names
#   candidate_dedupe_fields
#                       Tuple of candidate CSV column names used to deduplicate candidates
#   output_file_base    Base name (no extension) for the output CSV
#
# Exact-match and probabilistic-match attribute KEYS must align between
# target_attr_cols and candidate_attr_cols (the keys are shared; only the
# column names differ between the two sides).

MATCH_PAIR_CONFIGS = {

    # ----------------------------------------------------------
    # trustees: c3 trustees (targets) vs SEC board members (candidates)
    # ----------------------------------------------------------
    "trustees": {
        "target_file":          "c3_trustee_formatted_2020_2024_preprocessed.csv",
        "candidate_file":       "SEC_board_formatted_2020_2024_preprocessed.csv",
        "target_name_col":      "c3_trustee_name",
        "candidate_name_col":   "corp_director_name",
        "target_year_col":      "c3_year",
        "candidate_year_col":   "corp_year",
        "target_attr_cols": {
            "year":  "c3_year",
            "city":  "c3_city",
            "state": "c3_state",
            "zip":   "c3_zip",
            "title": "c3_trustee_title",
        },
        "candidate_attr_cols": {
            "year":  "corp_year",
            "city":  "corp_city",
            "state": "corp_state",
            "zip":   "corp_zip",
            "title": None,
        },
        "candidate_dedupe_fields": (
            "corp_director_name",
            "corp_position",
            "corp_year",
            "corp_cik",
        ),
        "blocking_attr_cols": {
            "target": {
                "state": "c3_state",
            },
            "candidate": {
                "state": "corp_state",
            },
        },
        "target_exclude_rules": [
            {"field": "c3_former_officer_indicator",        "exclude_if": "X"},
            {"field": "c3_highest_comp_employee_indicator", "exclude_if": "X"},
            {"field": "c3_key_employee_indicator",          "exclude_if": "X"},
        ],
        "zip_distance_config": {
            "target_field": "c3_zip",
            "candidate_field": "corp_zip",
            "max_miles": 100,
        },
        "prob_match_attributes": {
            "city": True,
            "zip": False,
            "zip_distance": False,
            "title": True,
        },
        "prob_match_weights": {
            "city": 1,
            "zip": 1,
            "zip_distance": 1,
            "title": 3,
        },
        "normalize_org_names": False,
        "output_file_base": "matched_board_members",
        "fuzzy_scorer": "WRatio",
        # "fuzzy_scorer": "token_sort_ratio",
        "title_match_values": ["TRUSTEE", "DIRECTOR", "BOARD", "BOARD MEMBER"],
    },

    # ----------------------------------------------------------
    # 527_committees: 527 committee officers (targets) vs SEC board members (candidates)
    # ----------------------------------------------------------
    "527_committees": {
        "target_file":          "FEC_cmte_formatted_2020_2024_preprocessed.csv",
        "candidate_file":       "IRS_8872_formatted_2020_2024_preprocessed.csv",
        "target_name_col":      "fec_cmte_name",
        "candidate_name_col":   "irs_8872_org_name",
        "target_year_col":      "fec_cmte_cycle",
        "candidate_year_col":   "irs_8872_combo_cycle",
        "target_attr_cols": {
            "year":  "fec_cmte_cycle",
            "street": "fec_cmte_address_line1",
            "city":  "fec_cmte_city",
            "state": "fec_cmte_state",
            "zip":   "fec_cmte_zip",
        },
        "candidate_attr_cols": {
            "year":  "irs_8872_combo_cycle",
            "street": "irs_8872_bus_address_line1",
            "city":  "irs_8872_bus_city",
            "state": "irs_8872_bus_state",
            "zip":   "irs_8872_bus_zip",
        },
        "candidate_dedupe_fields": (
            "irs_8872_combo_cycle",
            "irs_8872_org_name",
            "irs_8872_bus_state",
        ),
        "blocking_attr_cols": {
            "target": {
                "state": "fec_cmte_state",
            },
            "candidate": {
                "state": "irs_8872_bus_state",
            },
        },
        "zip_distance_config": {
            "target_field": "fec_cmte_zip",
            "candidate_field": "irs_8872_bus_zip",
            "max_miles": 100,
        },
        "prob_match_attributes": {
            "street": False,
            "city": True,
            "zip": True,
            "zip_distance": False,
        },
        "prob_match_weights": {
            "street": 0,
            "city": 5,
            "zip": 1,
            "zip_distance": 5,
        },
        "normalize_org_names": True,
        "output_file_base": "matched_527_committees",
        "fuzzy_scorer": "WRatio",
        # "fuzzy_scorer": "token_sort_ratio",
    },

    # ----------------------------------------------------------
    # pf_grants: private foundation grantees (targets) vs c3 organizations (candidates)
    # ----------------------------------------------------------
    "pf_grants": {
        "target_file":          "pf_grants_formatted_2020_2024_preprocessed.csv",
        "candidate_file":       "c3_recipients_formatted_2020_2024_preprocessed.csv",
        "target_name_col":      "pf_grantee_name_line1",
        "candidate_name_col":   "c3_name",
        "target_year_col":      "pf_year",
        "candidate_year_col":   "c3_year",
        "target_attr_cols": {
            "year":  "pf_year",
            "street": "pf_grantee_address_line1",
            "city":  "pf_grantee_city",
            "state": "pf_grantee_state",
            "zip":   "pf_grantee_zip",
        },
        "candidate_attr_cols": {
            "year":  "c3_year",
            "street": "c3_address_line1",
            "city":  "c3_city",
            "state": "c3_state",
            "zip":   "c3_zip",
        },
        "candidate_dedupe_fields": (
            "c3_year",
            "c3_ein",
            "c3_name",
        ),
        "blocking_attr_cols": {
            "target": {
                "state": "pf_grantee_state",
            },
            "candidate": {
                "state": "c3_state",
            },
        },
        "target_exclude_rules": [
            {"field": "pf_grantee_person_name", "exclude_if": "any_value"},
        ],
        "match_exclude_rules": [
            {
                "type": "grant_too_big",
                "target_field": "pf_grant_amount",
                "candidate_field": "c3_nongovernment_contributions",
            },
        ],
        "zip_distance_config": {
            "target_field": "pf_grantee_zip",
            "candidate_field": "c3_zip",
            "max_miles": 100,
        },
        "prob_match_attributes": {
            "street": True,
            "city": True,
            "zip": True,
            "zip_distance": False,
        },
        "prob_match_weights": {
            "street": 2,
            "city": 5,
            "zip": 2,
            "zip_distance": 5,
        },
        "normalize_org_names": True,
        "output_file_base": "matched_pf_grants",
        # "fuzzy_scorer": "WRatio",
        "fuzzy_scorer": "token_sort_ratio",
    },
}

# ============================================================
# SET COMMAND-LINE ARGUMENTS
# ============================================================

def parse_arguments():

    parser = argparse.ArgumentParser(description="Match board member CSV files.")

    parser.add_argument(
        "--match-pair",
        required=True,
        choices=list(MATCH_PAIR_CONFIGS.keys()),
        help=(
            "Which pair of files to match. "
            "Choices: " + ", ".join(MATCH_PAIR_CONFIGS.keys())
        ),
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path(r"..\data\preprocessed_csvs"),
        help="Directory containing preprocessed CSV files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(r"..\data\matched_csvs"),
        help="Directory where matched CSV files will be saved.",
    )
    parser.add_argument(
        "--target-file",
        default=None,
        help="Override the default target CSV filename for the chosen match pair.",
    )
    parser.add_argument(
        "--candidate-file",
        default=None,
        help="Override the default candidate CSV filename for the chosen match pair.",
    )
    parser.add_argument(
        "--max-targets",
        default=None,
        help="Number of target records to process (None = all).",
    )
    parser.add_argument(
        "--max-candidates",
        default=None,
        help="Number of candidate records to process (None = all).",
    )
    parser.add_argument(
        "--match-threshold",
        type=float,
        default=0.7,
        help="Overall and name score the match has to meet to qualify as a match. Default: 0.70."
    )
    parser.add_argument(
        "--length-threshold",
        type=float,
        default=0.7,
        help="length of target/candidate must be at least this percent of length of candidate/target to match. Default: 0.70."
    )
    parser.add_argument(
        "--year",
        default=None,
        type=lambda x: None if x.strip().lower() == "none" else x.strip(),
        help="Process only this year (e.g. 2024). Processes all years if omitted or None.",
    )
    parser.add_argument(
        "--create-sample-output",
        action="store_true",
        help="Create a random matched/unmatched validation sample."
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=300,
        help="Total validation sample size (must be even). Default: 300."
    )
    parser.add_argument(
        "--run-suffix",
        default=None,
        help="Custom suffix to identify the output file (e.g. test). Blank if None.",
    )

    args = parser.parse_args()

    return args

# ============================================================
# SET OTHER PARAMETERS
# ============================================================

# min_name_similarity_score = 70
# min_overall_match_score   = 70

# Which attributes require EXACT agreement for a match to be considered
# Keys must match keys in target_attr_cols / candidate_attr_cols
exact_match_attributes = {
    "year": True,
}

# Global probabilistic match defaults
# (overridden by pair-custom fields when necessary)
prob_match_attributes = {
    "city":  True,
    # "state": True,
    "zip":   True,
}

# Weights for probabilistic attributes
prob_match_weights = {
    "city":  5,
    # "state": 5,
    "zip":   1,
}

# Weights for combining name score and probabilistic score
name_score_weight = 0.75
prob_score_weight = 0.25

# cand_min_length_ratio = 0.70   # candidate name must be >= this fraction of target name length
# targ_min_length_ratio = 0.70   # target name must be >= this fraction of candidate name length

progress_interval = 1000

# ============================================================
# SYNONYM NORMALIZATION FUNCTIONS
# ============================================================

def load_org_synonyms(synonyms_file=None):
    if synonyms_file and Path(synonyms_file).is_file():
        with open(synonyms_file, encoding="utf-8") as f:
            return json.load(f)
    return {}

def normalize_org_name(name):
    name = basename(name) or name
    tokens = name.split()
    tokens = [ORG_NAME_SYNONYMS.get(token, token) for token in tokens]
    return " ".join(tokens)

_SYNONYMS_FILE    = Path(__file__).parent / "../settings/org_name_synonyms.json"
ORG_NAME_SYNONYMS = load_org_synonyms(_SYNONYMS_FILE)

# ============================================================
# ZIP CODE FUNCTIONS
# ============================================================

# Get the zip code engine
def get_nomi():
    global _nomi
    if _nomi is None:
        _nomi = pgeocode.Nominatim('us')
    return _nomi

# Return the first 5 digits of the zip code string
def clean_zip(zip_value):
    if not zip_value:
        return None
    # Strip whitespace, remove hyphens, take first 5 digits
    cleaned = str(zip_value).strip().replace("-", "")[:5]
    if not cleaned.isdigit():
        return None
    return cleaned.zfill(5)

# Calculate the distance between two zip codes (0-100, where 100 is same zip)
def zip_distance_score(target_zip_raw, candidate_zip_raw, max_miles):

    target_zip    = clean_zip(target_zip_raw)
    candidate_zip = clean_zip(candidate_zip_raw)

    if not target_zip or not candidate_zip:
        return None

    if target_zip == candidate_zip:
        return 100

    nomi = get_nomi()
    t    = nomi.query_postal_code(target_zip)
    c    = nomi.query_postal_code(candidate_zip)

    if t is None or c is None:
        return None

    t_lat, t_lng = t.latitude, t.longitude
    c_lat, c_lng = c.latitude, c.longitude

    if any(v != v for v in (t_lat, t_lng, c_lat, c_lng)):  # NaN check
        return None

    miles = geodesic((t_lat, t_lng), (c_lat, c_lng)).miles
    score = max(0.0, 100.0 * (1 - miles / max_miles))

    return score

# ============================================================
# FUNCTION TO RETURN PROBABILISTIC ATTRIBUTES
# ============================================================

def resolve_prob_config(cfg):
    """Return the prob attributes and weights for this match pair,
    falling back to globals if the config doesn't override them."""
    attributes = cfg.get("prob_match_attributes", prob_match_attributes)
    weights    = cfg.get("prob_match_weights",    prob_match_weights)
    return attributes, weights

# ============================================================
# FILE ARCHIVING FUNCTION
# ============================================================

def archive_output(output_file):

    if output_file.exists():

        old_timestamp = datetime.fromtimestamp(
            output_file.stat().st_mtime
        ).strftime("%Y%m%d_%H%M%S")

        archived_filename = f"{output_file.stem}_archived_{old_timestamp}.csv"
        archived_path = output_file.parent / archived_filename

        counter = 1
        while archived_path.exists():
            archived_filename = (
                f"{output_file.stem}_archived_{old_timestamp}_{counter}.csv"
            )
            archived_path = output_file.parent / archived_filename
            counter += 1

        output_file.rename(archived_path)
        print("Archived existing file:", archived_path.name)

# ============================================================
# YEAR-SPLITTING FUNCTION
# ============================================================

def split_csv_by_year(file_path, year_column, output_dir, years_filter=None):
    """Read once, write one temp CSV per year. Returns {year: Path}."""

    year_files   = {}
    year_writers = {}
    year_handles = {}

    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames

        for row in reader:

            # print("Sample year value:", repr(row.get(year_column, "")))
            # break
            
            year = row.get(year_column, "").strip()
            if year:
                year = str(int(float(year)))
                row[year_column] = year
            else:
                continue
            
            if years_filter and year not in years_filter:
                continue

            if year not in year_files:
                tmp = tempfile.NamedTemporaryFile(
                    mode="w", suffix=".csv", delete=False,
                    dir=output_dir, newline="", encoding="utf-8-sig"
                )
                year_handles[year] = tmp
                writer = csv.DictWriter(tmp, fieldnames=fieldnames)
                writer.writeheader()
                year_writers[year] = writer
                year_files[year] = Path(tmp.name)

            year_writers[year].writerow(row)

    for handle in year_handles.values():
        handle.close()

    return year_files

# ============================================================
# CSV LOADING FUNCTION
# ============================================================

def load_csv_records(file_path, name_column, attribute_columns, cfg, id_column=None):

    records       = []
    blank_records = 0

    # required_columns = [name_column] + list(attribute_columns.values())
    required_columns = [name_column] + [
        col for col in attribute_columns.values() if col is not None
    ]
    
    if id_column:
        required_columns.append(id_column)

    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        missing_columns = [
            col for col in required_columns
            if col not in (reader.fieldnames or [])
        ]
        if missing_columns:
            raise ValueError(
                f"Missing columns in {file_path.name}: {missing_columns}"
            )

        for row_number, row in enumerate(reader, start=2):
            name = row.get(name_column)
            if not name:
                blank_records += 1
                continue

            match_attributes = {
                key: row.get(col) if col is not None else None
                for key, col in attribute_columns.items()
            }

            record = {
                "name":             name,
                "normalized_name": normalize_org_name(name) if cfg.get("normalize_org_names") else name,
                "id":               row.get(id_column, "") if id_column else "",
                "source_row":       row_number,
                "match_attributes": match_attributes,
                "source_fields":    dict(row),
            }

            records.append(record)

    return records, blank_records

# ============================================================
# FUNCTIN TO LOAD TARGETS
# ============================================================

def load_targets(file_path, cfg):

    print("\nLoading targets")

    targets, blank_records = load_csv_records(
        file_path        = file_path,
        name_column      = cfg["target_name_col"],
        attribute_columns= cfg["target_attr_cols"],
        cfg              = cfg,
    )

    print(f"Target records loaded:      {len(targets):,}")
    print(f"Blank-name records skipped: {blank_records:,}")

    return targets

# ============================================================
# FUNCTION TO LOAD CANDIDATES
# ============================================================

def load_candidates(file_path, cfg):

    print("\nLoading candidates")

    candidates, blank_records = load_csv_records(
        file_path        = file_path,
        name_column      = cfg["candidate_name_col"],
        attribute_columns= cfg["candidate_attr_cols"],
        cfg              = cfg,
    )

    print(f"Candidate records loaded:   {len(candidates):,}")
    print(f"Blank-name records skipped: {blank_records:,}")

    return candidates

# ============================================================
# FUNCTION TO DEDUPLICATE CANDIDATES
# ============================================================

def deduplicate_candidates(candidates, cfg):

    seen_candidates = {}

    for candidate in candidates:
        candidate_key = tuple(
            candidate["source_fields"].get(field, "")
            for field in cfg["candidate_dedupe_fields"]
        )
        if candidate_key not in seen_candidates:
            seen_candidates[candidate_key] = candidate

    deduplicated_candidates = list(seen_candidates.values())
    removed_records = len(candidates) - len(deduplicated_candidates)

    print("\nCandidate deduplication complete.")
    print(f"Original candidates:    {len(candidates):,}")
    print(f"Unique candidates:      {len(deduplicated_candidates):,}")
    print(f"Duplicate records removed: {removed_records:,}")

    return deduplicated_candidates

# ============================================================
# EXACT MATCHING FUNCTIONS
# ============================================================

def build_exact_attribute_key(record):

    attributes = []

    for attribute, enabled in exact_match_attributes.items():
        if enabled:
            value = record["match_attributes"].get(attribute, "")
            if not value:
                return None
            attributes.append(value)

    return tuple(attributes)

# Build a key from the blocking fields for either a 
# target or candidate file
def build_blocking_key(record, blocking_col_map):

    values = []

    for col_name in blocking_col_map.values():
        value = record["source_fields"].get(col_name, "").strip()
        if not value:
            return None
        values.append(value) 

    return tuple(values)

def build_candidate_indexes(candidates, cfg):    # ← cfg must be a parameter

    blocking_candidate_cols = cfg.get("blocking_attr_cols", {}).get("candidate", {})

    exact_index = defaultdict(list)
    fuzzy_index = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))  # ← initialize it

    for candidate in candidates:
        attribute_key = build_exact_attribute_key(candidate)
        if attribute_key is None:
            continue

        blocking_key = build_blocking_key(candidate, blocking_candidate_cols)
        if blocking_candidate_cols and blocking_key is None:
            continue

        name        = candidate["name"]
        name_length = len(name)

        exact_index[(name, attribute_key, blocking_key)].append(candidate)      # ← blocking_key added
        fuzzy_index[blocking_key][attribute_key][name_length].append(candidate) # ← correct 3-level structure

    return exact_index, fuzzy_index

def build_target_index(targets, cfg):

    blocking_target_cols = cfg.get("blocking_attr_cols", {}).get("target", {})

    # target_index: blocking_key -> attribute_key -> name_length -> [targets]
    target_index = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

    for target in targets:
        attribute_key = build_exact_attribute_key(target)
        if attribute_key is None:
            continue

        blocking_key = build_blocking_key(target, blocking_target_cols)
        if blocking_target_cols and blocking_key is None:
            continue

        name        = target["name"]
        name_length = len(name)
        target_index[blocking_key][attribute_key][name_length].append(target)

    return target_index

# ============================================================
# PROBABILISTIC ATTRIBUTE SCORING FUNCTION
# ============================================================

def compare_probabilistic_attributes(target, candidate, cfg):

    attributes, weights = resolve_prob_config(cfg)

    attribute_scores = {}
    weighted_score   = 0
    total_weight     = 0

    for attribute, enabled in attributes.items():
        if not enabled:
            continue

        weight = weights.get(attribute, 1)

        # Special handling for zip distance
        if attribute == "zip_distance":
            zip_dist_cfg      = cfg.get("zip_distance_config", {})
            target_zip_raw    = target["source_fields"].get(zip_dist_cfg.get("target_field", ""), "")
            candidate_zip_raw = candidate["source_fields"].get(zip_dist_cfg.get("candidate_field", ""), "")
            max_miles         = zip_dist_cfg.get("max_miles", 100)
            attribute_score   = zip_distance_score(target_zip_raw, candidate_zip_raw, max_miles)

        # Special handling for titles
        if attribute == "title":
            title_match_values = cfg.get("title_match_values", [])
            target_value       = target["match_attributes"].get("title", "") or ""
            target_value       = target_value.upper().strip()
            if not target_value or not title_match_values:
                attribute_scores[attribute] = None
                continue
            attribute_score = 100 if any(
                v in target_value for v in title_match_values
            ) else 0

        else:
            target_value    = target["match_attributes"].get(attribute, "")
            candidate_value = candidate["match_attributes"].get(attribute, "")

            if not target_value or not candidate_value:
                attribute_scores[attribute] = None
                continue

            attribute_score = 100 if target_value == candidate_value else 0

        attribute_scores[attribute] = attribute_score

        if attribute_score is not None:
            weighted_score += attribute_score * weight
            total_weight   += weight

    prob_score = weighted_score / total_weight if total_weight > 0 else 0

    return prob_score, attribute_scores

# ============================================================
# BEST-CANDIDATE SELECTION FUNCTION
# ============================================================

def get_best_candidate(target, possible_candidates, match_stage, cfg, name_scores=None):

    best_match        = None
    best_overall_score = -1

    for candidate in possible_candidates:

        if fails_match_exclude_rules(target, candidate, cfg):
            continue

        prob_score, attribute_scores = compare_probabilistic_attributes(
            target, candidate, cfg
        )

        if match_stage == "exact":
            name_score = 100
            match_type = "exact_name"
        else:
            name_score = name_scores[candidate["source_row"]]
            match_type = "fuzzy_name"

        overall_score = (
            name_score * name_score_weight
            + prob_score * prob_score_weight
        )

        if overall_score > best_overall_score:
            best_overall_score = overall_score
            best_match = {
                "target":           target,
                "candidate":        candidate,
                "match_stage":      match_stage,
                "match_type":       match_type,
                "name_score":       name_score,
                "prob_score":       prob_score,
                "overall_score":    overall_score,
                "attribute_scores": attribute_scores,
            }

    return best_match

# ============================================================
# TARGET FIELD EXCLUSION FUNCTION
# ============================================================

def apply_target_exclude_rules(targets, cfg):

    rules = cfg.get("target_exclude_rules")
    if not rules:
        return targets

    filtered = []
    excluded = 0

    for target in targets:
        exclude = False
        for rule in rules:
            field = rule["field"]
            value = target["source_fields"].get(field, "").strip()
            if rule["exclude_if"] == "any_value" and value:
                exclude = True
                break
            elif value == rule["exclude_if"]:
                exclude = True
                break
        if exclude:
            excluded += 1
        else:
            filtered.append(target)

    print(f"Targets excluded by rules:  {excluded:,}")
    print(f"Targets remaining:          {len(filtered):,}")

    return filtered

# ============================================================
# MATCH CONDITION EXCLUSION FUNCTION
# ============================================================

def fails_match_exclude_rules(target, candidate, cfg):

    rules = cfg.get("match_exclude_rules")
    if not rules:
        return False

    for rule in rules:
        if rule["type"] == "grant_too_big":
            try:
                target_val    = float(target["source_fields"].get(rule["target_field"], "") or 0)
                candidate_val = float(candidate["source_fields"].get(rule["candidate_field"], "") or 0)
                if candidate_val > 0 and target_val > candidate_val:
                    return True
            except (ValueError, TypeError):
                pass  # if either field is non-numeric, skip the rule

    return False

# ============================================================
# PASS 1: EXACT-NAME MATCHING
# ============================================================

def match_exact_names(targets, exact_index, cfg):

    blocking_targ_cols = cfg.get("blocking_attr_cols", {}).get("target", {})

    exact_matches    = []
    unmatched_targets = []

    for target_number, target in enumerate(targets, start=1):

        if target_number % progress_interval == 0:
            print("-", end="", flush=True)

        attribute_key = build_exact_attribute_key(target)

        if attribute_key is None:
            unmatched_targets.append(target)
            continue

        blocking_key = build_blocking_key(target, blocking_targ_cols)
        if blocking_targ_cols and blocking_key is None:
            unmatched_targets.append(target)
            continue

        lookup_key = (target["name"], attribute_key, blocking_key)
        possible_candidates = exact_index.get(lookup_key, [])

        if not possible_candidates:
            unmatched_targets.append(target)
            continue

        best_match = get_best_candidate(
            target              = target,
            possible_candidates = possible_candidates,
            match_stage         = "exact",
            cfg                 = cfg,
        )

        if best_match is None:
            unmatched_targets.append(target)
        elif best_match["overall_score"] >= min_overall_match_score:
            exact_matches.append(best_match)
        else:
            unmatched_targets.append(target)

    print(f"\nProcessed {len(targets):,} targets.")

    return exact_matches, unmatched_targets

# ============================================================
# PASS 2: FUZZY-NAME MATCHING (candidate-driven)
# ============================================================

def match_fuzzy_names_by_candidates(unmatched_targets, fuzzy_index, target_index, cfg):
    """
    Iterate over candidates and find fuzzy-matching targets.

    Retains the best candidate for every target, INCLUDING
    candidates whose overall scores fall below the threshold.

    Returns two lists:
        fuzzy_matches: above-threshold matches
        below_threshold_matches: below-threshold candidates

    """

    blocking_cand_cols = cfg.get("blocking_attr_cols", {}).get("candidate", {})
    #blocking_configured = bool(blocking_cand_cols)

    best_matches_by_target = {}

    # Flatten candidates, keyed by blocking bucket
    all_candidates = []
    for blocking_key, attr_dict in fuzzy_index.items():
        for attribute_key, length_dict in attr_dict.items():
            for candidate_list in length_dict.values():
                for candidate in candidate_list:
                    all_candidates.append((blocking_key, attribute_key, candidate))

    print(f"Total candidates to process: {len(all_candidates):,}")

    for candidate_number, (blocking_key, attribute_key, candidate) in enumerate(
        all_candidates, start=1
    ):
        if candidate_number % progress_interval == 0:
            print(
                f"Processed {candidate_number:,} of "
                f"{len(all_candidates):,} candidates "
                f"({candidate_number / len(all_candidates):.1%})",
                flush=True,
            )

        candidate_name   = candidate["name"]
        candidate_length = len(candidate_name)

        # Right — look up the matching blocking bucket first, then attribute_key
        targets_by_length = target_index.get(blocking_key, {}).get(attribute_key, {})
        
        min_length = ceil(candidate_length * cand_min_length_ratio)
        max_length = int(candidate_length / targ_min_length_ratio)

        possible_targets = []
        for name_length in range(min_length, max_length + 1):
            possible_targets.extend(targets_by_length.get(name_length, []))

        if not possible_targets:
            continue

        target_names = [t["name"] for t in possible_targets]

        # Get scorer from configuration settings (default to WRatio)
        scorer_name = cfg.get("fuzzy_scorer", "WRatio")
        scorer = getattr(fuzz, scorer_name)


        fuzzy_results = process.extract(
            candidate_name,
            target_names,
            scorer = scorer,
            score_cutoff= min_name_similarity_score,
            limit = 20,
        )

        if not fuzzy_results:
            continue

        for target_name, name_score, target_position in fuzzy_results:

            target     = possible_targets[target_position]
            target_row = target["source_row"]

            prob_score, attribute_scores = compare_probabilistic_attributes(
                target, candidate, cfg
            )

            overall_score = (
                name_score * name_score_weight
                + prob_score * prob_score_weight
            )

            # if overall_score < min_overall_match_score:
            #     continue

            # Retain the best candidate for every target here so that
            # validation sampling can examine both sides of the threshold

            existing = best_matches_by_target.get(target_row)

            if existing is None or overall_score > existing["overall_score"]:
                best_matches_by_target[target_row] = {
                    "target": target,
                    "candidate": candidate,
                    "match_stage": "fuzzy",
                    "match_type": "fuzzy_name",
                    "name_score": name_score,
                    "prob_score": prob_score,
                    "overall_score": overall_score,
                    "attribute_scores": attribute_scores,
                }

    # Separate above- and below-threshold candidates
    all_fuzzy_matches = list(best_matches_by_target.values())
    
    fuzzy_matches = [
        match for match in all_fuzzy_matches
        if match["overall_score"] >= min_overall_match_score
    ]

    below_threshold_matches = [
        match for match in all_fuzzy_matches
        if match["overall_score"] < min_overall_match_score
    ]

    print(f"\nProcessed {len(all_candidates):,} candidates.")
    print(f"Above threshold: {len(fuzzy_matches):,}")
    print(f"Below threshold: {len(below_threshold_matches):,}")

    return fuzzy_matches, below_threshold_matches

# ============================================================
# WRITE MATCHES TO CSV
# ============================================================

def write_matches(matches, output_file, cfg):

    if not matches:
        print("\nNo matches to write.")
        return

    target_columns = list(matches[0]["target"]["source_fields"].keys())
    candidate_columns = list(matches[0]["candidate"]["source_fields"].keys())

    # Rename row_id in the column lists to match what we'll write
    target_columns = ["target_row_id" if c == "row_id" else c for c in target_columns]
    candidate_columns = ["candidate_row_id" if c == "row_id" else c for c in candidate_columns]

    # Name columns
    name_columns = [
        cfg["target_name_col"],
        cfg["candidate_name_col"],
        "name_score",
    ]

    # Exact-match attribute columns (one pair per attribute)
    attribute_columns = []
    for attribute, enabled in exact_match_attributes.items():
        if enabled:
            attribute_columns.extend([
                cfg["target_attr_cols"][attribute],
                cfg["candidate_attr_cols"][attribute],
            ])

    # Probabilistic attribute columns (target col, candidate col, score col)
    attributes, _ = resolve_prob_config(cfg)    # ← replaces global reference
    for attribute, enabled in attributes.items():
        if enabled:
            attribute_columns.extend([
                cfg["target_attr_cols"][attribute],
                cfg["candidate_attr_cols"][attribute],
                f"{attribute}_score",
            ])

    metadata_columns = [
        "match_stage",
        "match_type",
        "prob_score",
        "overall_score",
    ]

    source_row_columns = [
        "target_source_row",
        "candidate_source_row",
    ]

    organized_columns = (
        name_columns
        + attribute_columns
        + metadata_columns
        + source_row_columns
    )

    remaining_columns = [
        col for col in target_columns + candidate_columns
        if col not in organized_columns
    ]

    fieldnames = (
        name_columns
        + attribute_columns
        + metadata_columns
        + remaining_columns
        + source_row_columns
    )

    output_file.parent.mkdir(parents=True, exist_ok=True)
    archive_output(output_file)

    with open(output_file, "w", newline="", encoding="utf-8-sig") as f:

        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for match in matches:
            target    = match["target"]
            candidate = match["candidate"]

            output_row = {}

            target_fields = dict(target["source_fields"])
            candidate_fields = dict(candidate["source_fields"])

            if "row_id" in target_fields:
                target_fields["target_row_id"] = target_fields.pop("row_id")
            if "row_id" in candidate_fields:
                candidate_fields["candidate_row_id"] = candidate_fields.pop("row_id")

            output_row.update(target_fields)
            output_row.update(candidate_fields)

            # output_row.update(target["source_fields"])
            # output_row.update(candidate["source_fields"])
            
            output_row.update({
                "match_stage":          match["match_stage"],
                "match_type":           match["match_type"],
                "name_score":           match["name_score"],
                "prob_score":           match["prob_score"],
                "overall_score":        match["overall_score"],
                "target_source_row":    target["source_row"],
                "candidate_source_row": candidate["source_row"],
            })

            for attribute, score in match["attribute_scores"].items():
                output_row[f"{attribute}_score"] = score

            writer.writerow(output_row)

    print("\nMatched output written successfully.")
    print(f"Output file:          {output_file}")
    print(f"Matched pairs written: {len(matches):,}")

# ============================================================
# CREATE VALIDATION SAMPLE
# ============================================================

def write_validation_sample(
    matches,
    below_threshold_matches,
    output_file,
    sample_size,
    cfg
):

    """
    Create a validation sample containing:

        50% above-threshold matches
        50% below-threshold matches

    Both groups contain the best candidate identified for each target.
    """
    
    if sample_size <= 0 or sample_size % 2 != 0:
        raise ValueError("sample_size must be a positive, even integer.")

    sample_per_group = sample_size // 2

    if len(matches) < sample_per_group:
        raise ValueError(
            f"Not enough above-threshold matches. "
            f"Requested {sample_per_group:,}, "
            f"but only {len(matches):,} are available."
        )

    if len(below_threshold_matches) < sample_per_group:
        raise ValueError(
            f"Not enough below-threshold matches. "
            f"Requested {sample_per_group:,}, "
            f"but only {len(below_threshold_matches):,} are available."
        )

    # Randomly sample matched and unmatched records
    sampled_matches = random.sample(matches, sample_per_group)
    sampled_below_threshold = random.sample(below_threshold_matches, sample_per_group)

    # Determine source columns
    target_columns = list(sampled_matches[0]["target"]["source_fields"].keys())
    candidate_columns = list(sampled_matches[0]["candidate"]["source_fields"].keys())

    # Rename row_id in the column lists to match what we'll write
    target_columns = ["target_row_id" if c == "row_id" else c for c in target_columns]
    candidate_columns = ["candidate_row_id" if c == "row_id" else c for c in candidate_columns]

    # Name columns
    name_columns = [
        cfg["target_name_col"],
        cfg["candidate_name_col"],
        "name_score",
    ]

    # Exact-match attribute columns
    attribute_columns = []
    for attribute, enabled in exact_match_attributes.items():
        if enabled:
            attribute_columns.extend([
                cfg["target_attr_cols"][attribute],
                cfg["candidate_attr_cols"][attribute],
            ])

    # Probabilistic attribute columns
    attributes, _ = resolve_prob_config(cfg)
    for attribute, enabled in attributes.items():
        if enabled:
            attribute_columns.extend([
                cfg["target_attr_cols"][attribute],
                cfg["candidate_attr_cols"][attribute],
                f"{attribute}_score",
            ])

    # Metadata columns
    metadata_columns = [
        "match_stage",
        "match_type",
        "prob_score",
        "overall_score",
    ]

    # Source-row columns
    source_row_columns = [
        "target_source_row",
        "candidate_source_row",
    ]

    # Identify columns not already organized
    organized_columns = (
        name_columns
        + attribute_columns
        + metadata_columns
        + source_row_columns
    )

    remaining_columns = [
        col for col in target_columns + candidate_columns
        if col not in organized_columns
    ]

    # Final column order
    fieldnames = (
        ["actual_match", "predicted_match"]
        + name_columns
        + attribute_columns
        + metadata_columns
        + remaining_columns
        + source_row_columns
    )
    
    # Build combined output rows
    output_rows = []

    # Above-threshold records

    for match in sampled_matches:

        output_row = {
            "actual_match": "",
            "predicted_match": 1,
        }

        # output_row.update(match["target"]["source_fields"])
        # output_row.update(match["candidate"]["source_fields"])

        target_fields = dict(target["source_fields"])
        candidate_fields = dict(candidate["source_fields"])

        if "row_id" in target_fields:
            target_fields["target_row_id"] = target_fields.pop("row_id")
        if "row_id" in candidate_fields:
            candidate_fields["candidate_row_id"] = candidate_fields.pop("row_id")

        output_row.update(target_fields)
        output_row.update(candidate_fields)

        output_row.update({
            "match_stage": match["match_stage"],
            "match_type": match["match_type"],
            "name_score": match["name_score"],
            "prob_score": match["prob_score"],
            "overall_score": match["overall_score"],
            "target_source_row": match["target"]["source_row"],
            "candidate_source_row": match["candidate"]["source_row"],
        })

        for attribute, score in match["attribute_scores"].items():
            output_row[f"{attribute}_score"] = score

        output_rows.append(output_row)

    # Below-threshold records

    for match in sampled_below_threshold:

        output_row = {
            "actual_match": "",
            "predicted_match": 0,
        }

        output_row.update(match["target"]["source_fields"])
        output_row.update(match["candidate"]["source_fields"])

        output_row.update({
            "match_stage": match["match_stage"],
            "match_type": match["match_type"],
            "name_score": match["name_score"],
            "prob_score": match["prob_score"],
            "overall_score": match["overall_score"],
            "target_source_row": match["target"]["source_row"],
            "candidate_source_row": match["candidate"]["source_row"],
        })

        for attribute, score in match["attribute_scores"].items():
            output_row[f"{attribute}_score"] = score

        output_rows.append(output_row)

    # Shuffle records together
    # random.shuffle(output_rows)

    # Write CSV
    output_file.parent.mkdir(parents=True, exist_ok=True)
    archive_output(output_file)

    with open(output_file, "w", newline="", encoding="utf-8-sig") as f:

        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)

    print("\nValidation sample written successfully.")
    print(f"Output file:                 {output_file}")
    print(f"Above-threshold records:     {len(sampled_matches):,}")
    print(f"Below-threshold records:     {len(sampled_below_threshold):,}")
    print(f"Total records:               {len(output_rows):,}")
    
# ============================================================
# MAIN PROCESSING FUNCTION
# ============================================================

def main():

    args = parse_arguments()

    # Set match and length thresholds from arguments
    global min_name_similarity_score, min_overall_match_score
    global cand_min_length_ratio, targ_min_length_ratio

    min_overall_match_score   = args.match_threshold * 100
    min_name_similarity_score = args.match_threshold * 100
    cand_min_length_ratio     = args.length_threshold
    targ_min_length_ratio     = args.length_threshold

    # Load the config for the chosen match pair
    cfg = MATCH_PAIR_CONFIGS[args.match_pair]

    print(f"\nMatch pair: {args.match_pair}")

    input_dir  = args.input_dir
    output_dir = args.output_dir

    if not input_dir.is_dir():
        raise FileNotFoundError(f"Input directory not found: {input_dir}")

    # Resolve file paths: command-line overrides take priority over config defaults
    target_file    = input_dir / (args.target_file    or cfg["target_file"])
    candidate_file = input_dir / (args.candidate_file or cfg["candidate_file"])

    for file_path in (target_file, candidate_file):
        if not file_path.is_file():
            raise FileNotFoundError(f"Input file not found: {file_path}")
        print(f"Found input file: {file_path.name}")

    # Create output dir early so temp files can land there
    output_dir.mkdir(parents=True, exist_ok=True)

    years_filter = {args.year} if args.year else None

    print("\nSplitting target file by year")
    target_year_files = split_csv_by_year(
        target_file, cfg["target_year_col"], output_dir, years_filter
    )

    # import csv
    # for year, path in target_year_files.items():
    #     with open(path, newline="", encoding="utf-8-sig") as f:
    #         reader = csv.DictReader(f)
    #         row = next(reader)
    #         print(f"Year {year} temp file sample year value: {repr(row[cfg['target_year_col']])}")
    #     break

    print("Splitting candidate file by year")
    candidate_year_files = split_csv_by_year(
        candidate_file, cfg["candidate_year_col"], output_dir, years_filter
    )

    print("Years found:", sorted(target_year_files.keys()))

    # print("\nYEAR SPLITTING DIAGNOSTICS")
    # print("-" * 50)
    # print(f"Target year column:    {cfg['target_year_col']}")
    # print(f"Candidate year column: {cfg['candidate_year_col']}")
    # print(f"Year filter:           {years_filter}")
    # print(f"Target years found:    {sorted(target_year_files.keys())}")
    # print(f"Candidate years found: {sorted(candidate_year_files.keys())}")

    all_exact_matches = []
    all_fuzzy_matches = []
    all_below_threshold_matches = []
    all_unmatched_targets = []
    total_targets     = 0

    try:
        years_to_process = (
            [args.year] if args.year
            else sorted(target_year_files.keys())
        )

        for year in years_to_process:

            print("\n" + "=" * 55)
            print(f"PROCESSING YEAR: {year}")
            print("=" * 55)

            if year not in target_year_files:
                print(f"No targets for year {year}, skipping.")
                continue

            if year not in candidate_year_files:
                print(f"No candidates for year {year}, skipping.")
                continue

            year_targets = load_targets(target_year_files[year], cfg)
            year_targets = apply_target_exclude_rules(year_targets, cfg)

            year_candidates = load_candidates(candidate_year_files[year], cfg)
            year_candidates = deduplicate_candidates(year_candidates, cfg)

            print("\nYEAR VALUE DIAGNOSTICS")

            print("Target year values:")
            print({
                repr(t["match_attributes"]["year"])
                for t in year_targets
            })

            print("Candidate year values:")
            print({
                repr(c["match_attributes"]["year"])
                for c in year_candidates
            })

            total_targets += len(year_targets)

            print(f"Targets:    {len(year_targets):,}")
            print(f"Candidates: {len(year_candidates):,}")

            if not year_targets:
                print("No targets for this year. Skipping.")
                continue

            if not year_candidates:
                print("No candidates for this year. Skipping.")
                continue

            print("\nBuilding candidate indexes")
            exact_index, fuzzy_index = build_candidate_indexes(year_candidates, cfg)
            print("Built candidate indexes")

            blocking_candidate_cols = cfg.get("blocking_attr_cols", {}).get("candidate", {})
            if blocking_candidate_cols:
                blocking_buckets = list(fuzzy_index.keys())
                print(f"Blocking on: {list(blocking_candidate_cols.keys())}")
                print(f"Candidate blocking buckets found: {len(blocking_buckets):,}")
                print(f"Bucket values: {sorted(blocking_buckets)}")
            else:
                print("No blocking configured — all candidates in one bucket")
                
            # PASS 1: EXACT MATCHING
            print("\nPASS 1: EXACT-NAME MATCHING")

            exact_matches, unmatched_targets = match_exact_names(
                year_targets, exact_index, cfg
            )

            print(f"Targets with exact matches: {len(exact_matches):,}")
            print(f"Targets remaining:          {len(unmatched_targets):,}")

            # PASS 2: FUZZY MATCHING
            print("\nPASS 2: FUZZY-NAME MATCHING")

            target_index = build_target_index(unmatched_targets, cfg)

            blocking_target_cols = cfg.get("blocking_attr_cols", {}).get("target", {})
            if blocking_target_cols:
                target_buckets = list(target_index.keys())
                print(f"Target blocking buckets found: {len(target_buckets):,}")
                print(f"Bucket values: {sorted(target_buckets)}")
                
            fuzzy_matches, below_threshold_matches = (
                match_fuzzy_names_by_candidates(
                    unmatched_targets,
                    fuzzy_index,
                    target_index,
                    cfg
                )
            )

            print(f"Targets with fuzzy matches above threshold: "
                  f"{len(fuzzy_matches):,}")

            print(f"Targets with fuzzy matches below threshold: "
                  f"{len(below_threshold_matches):,}")

            # Identify targets with no potential candidate
            fuzzy_matched_rows = {
                match["target"]["source_row"]
                for match in (
                    fuzzy_matches + below_threshold_matches
                )
            }

            final_unmatched_targets = [
                target for target in unmatched_targets
                if target["source_row"] not in fuzzy_matched_rows
            ]

            all_unmatched_targets.extend(final_unmatched_targets)

            # Accumulate results
            all_exact_matches.extend(exact_matches)
            all_fuzzy_matches.extend(fuzzy_matches)
            all_below_threshold_matches.extend(below_threshold_matches)

            del year_targets, year_candidates

    finally:

        # Remove temporary year files
        for path in (
            list(target_year_files.values())
            + list(candidate_year_files.values())
        ):
            path.unlink(missing_ok=True)

    all_matches = all_exact_matches + all_fuzzy_matches

    print("\n" + "=" * 55)
    print("MATCHING SUMMARY")
    print("=" * 55)
    print(f"Exact matches:                  {len(all_exact_matches):,}")
    print(f"Fuzzy matches above threshold:  {len(all_fuzzy_matches):,}")
    print(f"Fuzzy matches below threshold:  {len(all_below_threshold_matches):,}")
    print(f"Total accepted matches:         {len(all_matches):,}")
    print(f"Unmatched targets:              {len(all_unmatched_targets):,}")
    print(f"Total targets:                  {total_targets:,}")

    suffix = f"_{args.run_suffix}" if args.run_suffix else ""
    year_tag = f"_{args.year}" if args.year else ""
    output_file = output_dir / f"{cfg['output_file_base']}{year_tag}{suffix}.csv"

    write_matches(
        matches=all_matches,
        output_file=output_file,
        cfg=cfg,
    )

    # Create validation sample if requested
    if args.create_sample_output:

        validation_dir = Path("../data/match_validation_csvs")

        validation_file = (
            validation_dir /
            f"{cfg['output_file_base']}{year_tag}{suffix}_validation_sample.csv"
        )

        write_validation_sample(
            matches=all_matches,
            below_threshold_matches=all_below_threshold_matches,
            output_file=validation_file,
            sample_size=args.sample_size,
            cfg=cfg
        )

# ============================================================
# RUN THE MATCH!!
# ============================================================

if __name__ == "__main__":
    main()