# ============================================================
#
# penelope_preprocessing.py
#
# This file is part of the PeNeLoPe project
# created for my UVM CSYS 5909 NLP Fall 2026 final project
#
# Reads in narrow versions of the source CSVs
# preprocesses them for matching per my close reading
# and outputs those records as a preprocessed CSV file 
# for matching 
#
# ============================================================

'''
Arguments:

    INPUT_DIR	        Where the narrow CSV files live
    OUTPUT_DIR	        Where preprocessed files will go
    FILE        	    A specific filename, or None for all files
    YEAR                The year to run for (NULL = all)
    YEAR_FIELD          the field in the data that holds the year
    PROCESS_AS_FILE     The file to use as a model for preprocessing this file
                            (if this file is an alternate version of an existing file)

Use:

    python penelope_preprocessing.py --input-dir "../data/narrow_csvs" --output-dir "../data/preprocessed_csvs"

    python penelope_preprocessing.py --file pf_grants_formatted_2020_2024_sample_100k.csv --process-as-file pf_grants_formatted_2020_2024.csv

    python penelope_preprocessing.py --file directors.csv --year 2024 --year-field year
 
    python penelope_preprocessing.py --help 

'''

# import csv
# import os
# import re
from pathlib import Path
import pandas as pd
import argparse
from datetime import datetime

# ============================================================
# SET COMMAND-LINE ARGUMENTS
# ============================================================

def parse_arguments():

    parser = argparse.ArgumentParser(description="Pre-process CSV files for matching.")

    # Input and output directories
    parser.add_argument("--input-dir", type=Path, default=Path(r"..\data\narrow_csvs"), help="Directory containing original narrow CSV files.")
    parser.add_argument("--output-dir", type=Path, default=Path(r"..\data\preprocessed_csvs"), help="Directory where preprocessed CSV files will be saved.")

    # Specify files
    parser.add_argument("--file", default="IRS_8872_formatted_2020_2024.csv", help="Specific CSV filename, or 'all' to process every CSV file.")
    parser.add_argument("--process-as-file", default=None, help="The file to use as a model for preprocessing this file (if this file is an alternate version of an existing file).")

    # Other arguments
    # Filter by year
    parser.add_argument("--year", type=int, default=None, help="Specific year to process, or leave out to process all years.")
    parser.add_argument("--year-field", default=None, help="Name of the column containing the year.")

    args = parser.parse_args()

    return args

# ============================================================
# STATE FIELD SETTINGS
# ============================================================

state_fields = {
    "SEC_board_formatted_2020_2024.csv": "corp_state",
    "c3_trustee_formatted_2020_2024.csv": "c3_trustee_state",
    "FEC_cmte_formatted_2020_2024.csv": "fec_cmte_state",
    "IRS_8872_formatted_2020_2024.csv": "irs_8872_state",
    # "FEC_cand_formatted_2020_2024.csv": "fec_cand_state",
    # "IRS_skedb_formatted_2020_2024.csv": "irs_skedb_state",
    "FEC_ind_formatted_2020_2024.csv": "fec_ind_state",
    "IRS_skeda_formatted_2020_2024.csv": "irs_skeda_state",
    "pf_grants_formatted_2020_2024.csv": "pf_state",
    "c3_recipients_formatted_2020_2024.csv": "c3_state",
    # "c3_cfs_formatted_2020_2024.csv": "cf_state",
}

# ============================================================
# STOP WORD SETTINGS
# ============================================================

# Set lists of stop words
stopwords_by_field = {

    # Maybe for corp_qual_just remove all NLTK stopwords?
    "SEC_board_formatted_2020_2024.csv": {
        "corp_position": {"AND", "THE", "OF", "&", "FORMER", "FMR", "RETIRED", "INTERIM"},
        "corp_qualifications": {"INC", "CORP", "LLC", "LTD", "THE", "OF", "AND", "IN", "FROM", "TO", "AT"},
    },
    "c3_trustee_formatted_2020_2024.csv": {
        "c3_trustee_title": {"OF", "&", "AS", "AND"},
    },
    "FEC_cmte_formatted_2020_2024.csv": {
        "fec_cmte_name": {"AND", "THE", "OF", "ON", "&", "TO", "FOR", "A", "INC", "LLP", "LP", "LLC"},
    },
    "IRS_8872_formatted_2020_2024.csv": {
        "irs_8872_org_name": {"AND", "THE", "OF", "ON", "&", "TO", "FOR", "A", "INC", "LLP", "LP", "LLC"},
    },
    "pf_grants_formatted_2020_2024.csv": {
        "pf_grantee_name_line1": {"AND", "THE", "OF", "ON", "&", "TO", "FOR", "A", "INC"},
        "pf_grantee_address_line1": {"AND", "THE", "OF", "ON", "&", "TO", "FOR", "A", "INC"},
        "pf_grantee_city": {"AND", "THE", "OF", "ON", "&", "TO", "FOR", "A", "INC"},
    },
    "c3_recipients_formatted_2020_2024.csv": {
        "c3_name": {"AND", "THE", "OF", "ON", "&", "TO", "FOR", "A", "INC", "LLP", "LP", "LLC", "LTC", "DBA", "C/O"},
        "c3_address_line1": {"C/O", "XXX-XX-XXXX"},
        "c3_city": {"C/O", "XXX-XX-XXXX"},
    },
    "FEC_ind_formatted_2020_2024.csv": {
        "fec_ind_employer": {"THE", "N A", "&", "INC", "LC", "LP", "LLC", "LLP", "LTD", "LTC", "DBA", "C/O"},
    },
    "IRS_skeda_formatted_2020_2024.csv": {
        "irs_skeda_contributor_employer": {"THE", "N A", "&", "INC", "LC", "LP", "LLC", "LLP", "LTD", "LTC", "DBA", "C/O"},
    },

}

# ============================================================
# PUNCTUATION REPLACEMENT SETTINGS
# ============================================================

punctuation_replacement_by_field = {
    "SEC_board_formatted_2020_2024.csv": {
        "corp_position": {"-", "/"},
        "corp_qualifications": {"-", "/"},
    },
    "c3_trustee_formatted_2020_2024.csv": {
        "c3_trustee_name": {"-", "/"},
    },
    "FEC_cmte_formatted_2020_2024.csv": {
        "fec_cmte_name": {"-", "/"},
        "fec_cmte_city": {"-", "/"},
    },
    "IRS_8872_formatted_2020_2024.csv": {
        "irs_8872_org_name": {"-", "/"},
    },
    "pf_grants_formatted_2020_2024.csv": {
        "pf_grantee_name_line1": {"-", "/"},
        "pf_grantee_address_line1": {"-", "/"},
        "pf_grantee_city": {"-", "/"},
    },
    "c3_recipients_formatted_2020_2024.csv": {
        "c3_name": {"-", "/"},
        "c3_address_line1": {"-", "/"},
        "c3_city": {"-", "/"},
    },
    "FEC_ind_formatted_2020_2024.csv": {
        "fec_ind_name": {"-", "/", "\'"},
        "fec_ind_city": {"-", "/", "\'"},
        "fec_ind_employer": {"-", "/", "\'"},
    },
    "IRS_skeda_formatted_2020_2024.csv": {
        "irs_skeda_contributor_name": {"-", "/", "\'"},
        "irs_skeda_contributor_city": {"-", "/", "\'"},
        "irs_skeda_contributor_employer": {"-", "/", "\'"},
    },
}

# ============================================================
# PUNCTUATION REMOVAL SETTINGS
# ============================================================

punctuation_removal_by_field = {
    "SEC_board_formatted_2020_2024.csv": {
        "corp_position": {".", ",", ":", ";", "(", ")"},
        "corp_qualifications": {".", ",", ":", ";", "(", ")", "[", "]"},
    },
    "c3_trustee_formatted_2020_2024.csv": {
        "c3_trustee_name": {".", ",", ":", ";"},
    },
    "FEC_cmte_formatted_2020_2024.csv": {
        "fec_cmte_name": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "fec_cmte_city": {".", ",", ":", ";", "(", ")", "\'", "\""},
    },
    "IRS_8872_formatted_2020_2024.csv": {
        "irs_8872_org_name": {".", ",", ":", ";", "(", ")", "\'", "\""},
    },
    "pf_grants_formatted_2020_2024.csv": {
        "pf_grantee_name_line1": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "pf_grantee_address_line1": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "pf_grantee_city": {".", ",", ":", ";", "(", ")", "\'", "\""},
    },
    "c3_recipients_formatted_2020_2024.csv": {
        "c3_name": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "c3_address_line1": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "c3_city": {".", ",", ":", ";", "(", ")", "\'", "\""},
    },
    "FEC_ind_formatted_2020_2024.csv": {
        "fec_ind_name": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "fec_ind_city": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "fec_ind_employer": {".", ",", ":", ";", "(", ")", "\'", "\""},
    },
    "IRS_skeda_formatted_2020_2024.csv": {
        "irs_skeda_contributor_name": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "irs_skeda_contributor_city": {".", ",", ":", ";", "(", ")", "\'", "\""},
        "irs_skeda_contributor_employer": {".", ",", ":", ";", "(", ")", "\'", "\""},
    },
}

# ============================================================
# FILE ARCHIVING FUNCTION
# ============================================================

def archive_output(output_file):

    if output_file.exists():

        # Get modification time of existing file
        old_timestamp = datetime.fromtimestamp(
            output_file.stat().st_mtime
        ).strftime("%Y%m%d_%H%M%S")

        archived_filename = (
            f"{output_file.stem}_archived_{old_timestamp}.csv"
        )

        archived_path = output_file.parent / archived_filename

        # Avoid overwriting an archive created in the same second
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
# GENERAL PREPROCESSING FUNCTIONS FOR ALL FILES
# ============================================================

# General preprocessing for entire table
def preprocess_table_before(df):

    # Set all string fields to uppercase
    df = df.apply(
        lambda col: col.str.upper()
        if col.dtype == "object" or isinstance(col.dtype, pd.StringDtype)
        else col
    )

    return df

# General preprocessing for entire table at end of preprocessing, including:
# - whitespace cleanup
def preprocess_table_after(df):

    # Clean up whitespace in all string fields
    df = df.apply(
        lambda col: col.str.strip().str.replace(r"\s+", " ", regex=True)
        if col.dtype == "object" or isinstance(col.dtype, pd.StringDtype)
        else col
    )

    return df

# Preprocess state
def preprocess_state(state_field):

    other_states = ["AA", "ZZ", "VI", "PR", "GU", "AS", "MP", "NB", "<NA>", "US"]
    state_field = state_field.copy()
    state_field.loc[state_field.isin(other_states)] = "OT"

    return state_field

# Filter records by year
def filter_by_year(df, year, year_field):

    # Skip filtering if no year was specified
    if year is None:
        return df

    if year_field is None:
        raise ValueError("--year-field must be specified when using --year.")

    if year_field not in df.columns:
        raise ValueError(f"Year field '{year_field}' not found in CSV.")

    df = df[df[year_field].astype(str) == str(year)].copy()

    print(f"Filtered to {year}: {len(df):,} records")

    return df

# ============================================================
# FILE-SPECIFIC PREPROCESSING FUNCTIONS
# ============================================================

# Preprocess stopwords by field
def preprocess_stopwords(df, file_name):

    field_stopwords = stopwords_by_field.get(file_name, {})

    for field, stopwords in field_stopwords.items():

        if field in df.columns:

            df[field] = df[field].apply(
                lambda value: " ".join(
                    word for word in value.split()
                    if word not in stopwords
                ) if isinstance(value, str) else value
            )

        else:
            print(f"WARNING: {field} not found in {file_name}")

    return df

# Punctuation replacement function
def replace_punctuation(df, file_name):

    field_punctuation = punctuation_replacement_by_field.get(file_name, {})
    for field, punctuation in field_punctuation.items():
        if field in df.columns:
            # Create a translation table that removes the specified characters
            translation_table = str.maketrans("", "", "".join(punctuation))
            df[field] = df[field].apply(
                lambda value: value.translate(translation_table)
                if isinstance(value, str) else value
            )
        else:
            print(f"WARNING: {field} not found in {file_name}")

    return df

# Punctuation removal function
def remove_punctuation(df, file_name):

    field_punctuation = punctuation_removal_by_field.get(file_name, {})
    for field, punctuation in field_punctuation.items():
        if field in df.columns:
            # Create a translation table that removes the specified characters
            translation_table = str.maketrans("", "", "".join(punctuation))
            df[field] = df[field].apply(
                lambda value: value.translate(translation_table)
                if isinstance(value, str) else value
            )
        else:
            print(f"WARNING: {field} not found in {file_name}")

    return df

# ============================================================
# ALL-PREPROCESSING FUNCTION
# ============================================================

def preprocess_csv(
    file_path,
    output_dir,
    state_field,
    year=None,
    year_field=None,
    process_as_file=None,
):

    print(f"\nPre-processing: {file_path.name}")

    # Use process_as_file as the lookup key if provided
    lookup_name = process_as_file if process_as_file else file_path.name

    # Read CSV
    df = pd.read_csv(file_path)

    # Filter by year, if specified
    df = filter_by_year(df, year, year_field)

    # PREPROCESSING BEFORE

    # Upper case all fields, etc.
    df = preprocess_table_before(df)

    # PREPROCESSING BY FIELD

    # Preprocess state
    if state_field is not None and state_field in df.columns:
        df[state_field] = preprocess_state(df[state_field])

    # Preprocess stop words
    # Remove field-specific stopwords
    df = preprocess_stopwords(df, lookup_name)

    # Replace hyphens/slashes
    df = replace_punctuation(df, lookup_name)

    # Handle multiple names, reversed names, multiple titles
    # (Have to do before removing punctuation)

    # Remove punctuation
    df = remove_punctuation(df, lookup_name)


    # PREPROCESSING AFTER

    # White space cleanup, etc.
    df = preprocess_table_after(df)

    # Add unique row ID
    df.insert(0, "row_id", range(1, len(df) + 1))

    # SAVE OUTPUT

    output_dir.mkdir(parents=True, exist_ok=True)
    # output_file = output_dir / f"{file_path.stem}_preprocessed.csv"
    year_suffix = f"_{year}" if year is not None else ""
    output_file = output_dir / f"{file_path.stem}{year_suffix}_preprocessed.csv"

    archive_output(output_file)

    df.to_csv(output_file, index=False)

    print(f"Output file: {output_file.name}")

# ============================================================
# MAIN PROCESSING
# ============================================================

def main():

    args = parse_arguments()

    input_dir = args.input_dir
    output_dir = args.output_dir

    if not input_dir.is_dir():
        raise FileNotFoundError(
            f"Input directory not found: {input_dir}"
        )

    if args.file.lower() == "all":
        files = sorted(input_dir.glob("*.csv"))
    else:
        files = [input_dir / args.file]
        if not files[0].is_file():
            raise FileNotFoundError(files[0])

    if not files:
        print("No CSV files found.")
        return

    print(f"Found {len(files)} file(s).")

    for file_path in files:

        state_field = state_fields.get(file_path.name)

        preprocess_csv(
            file_path=file_path,
            output_dir=output_dir,
            state_field=state_field,
            year=args.year,
            year_field=args.year_field,
            process_as_file=args.process_as_file if args.process_as_file != args.file else None,
        )

    print("\nFinished!")

# Execute script
if __name__ == "__main__":
    main()