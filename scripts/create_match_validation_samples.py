# ============================================================
#
# create_match_validation_samples.py
#
# This file is part of the PeNeLoPe project
# created for my UVM CSYS 5909 NLP Fall 2026 final project
#
# Reads in one or all files in a given directory
# Pulls NUM_FIRST_LAST records from the beginning and end of the file
# as well as NUM_MIDDLE records from elsewhere in the file
# (without replacement)
# and outputs those records as a CSV file for close reading 
#
# ============================================================

'''
Arguments:

    INPUT_DIR	        Where the original CSV files live
    OUTPUT_DIR	        Where sampled files will go
    FILE_TO_PROCESS	    A specific filename, or None for all files
    NUM_FIRST_LAST      Number of records from the beginning AND end
    NUM_MIDDLE  	    Number of random records from the middle
    RANDOM_STATE	    Seed for randomization

Use:

    python create_match_validation_samples.py --input-dir "../data/matched_csvs" --output-dir "../data/match_validation_csvs" --file all --num-first-last 0 --num-middle 300 --seed 17

    python create_match_validation_samples.py --file directors.csv --num-middle 300

    python create_match_validation_samples.py --help 

'''

from pathlib import Path
import pandas as pd
import argparse
from datetime import datetime

# ============================================================
# COMMAND-LINE ARGUMENTS
# ============================================================

def parse_arguments():

    parser = argparse.ArgumentParser(
        description="Create match validation samples from matched CSV files."
    )

    # Input and output directories
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path(r"..\data\matched_csvs"),
        help="Directory containing original CSV files."
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(r"..\data\match_validation_csvs"),
        help="Directory where sampled CSV files will be saved."
    )

    # File selection
    parser.add_argument(
        "--file",
        default="all",
        help="Specific CSV filename, or 'all' to process every CSV file."
    )

    # Sampling parameters
    parser.add_argument(
        "--num-first-last",
        type=int,
        default=0,
        help="Number of records to select from both beginning and end."
    )

    parser.add_argument(
        "--num-middle",
        type=int,
        default=300,
        help="Number of random records to select from the middle."
    )

    # Random seed
    parser.add_argument(
        "--seed",
        type=int,
        default=17,
        help="Random seed for reproducible sampling."
    )

    args = parser.parse_args()

    # Validate sample sizes
    if args.num_first_last < 0 or args.num_middle < 0:
        parser.error("Sample sizes must be nonnegative.")

    return args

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
# SAMPLING FUNCTION
# ============================================================

def sample_csv(file_path, output_dir, num_first_last, num_middle, random_state=17):

    print(f"\nProcessing: {file_path.name}")

    # Read CSV
    df = pd.read_csv(file_path)

    # Number of records in the file
    n = len(df)

    # Identify first num_first_last and last num_first_last records
    first_indices = set(range(min(num_first_last, n)))
    last_indices = set(range(max(0, n - num_first_last), n))

    # Identify records available for random sampling
    excluded_indices = first_indices | last_indices

    middle_indices = [
        i for i in range(n)
        if i not in excluded_indices
    ]

    # Select up to num_middle random records from the middle
    random_count = min(num_middle, len(middle_indices))

    random_indices = (
        df.loc[middle_indices]
        .sample(n=random_count, random_state=random_state)
        .index.tolist()
    )

    # Combine selected indices
    selected_indices = sorted(
        first_indices | last_indices | set(random_indices)
    )

    # Extract selected records
    sample = df.loc[selected_indices].copy()

    # Save sampled records
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / f"{file_path.stem}_sample.csv"

    # Archive previous output if it exists
    archive_output(output_file)

    # Save new sample
    sample.to_csv(output_file, index=False)

    print(f"Original records: {n:,}")
    print(f"Records sampled:  {len(sample):,}")
    print(f"Output file: {output_file.name}")

# ============================================================
# PROCESSING
# ============================================================

def main():

    # Read command-line arguments
    args = parse_arguments()

    # Identify input and output directories
    input_dir = args.input_dir
    output_dir = args.output_dir

    # Check that input directory exists
    if not input_dir.is_dir():
        raise FileNotFoundError(
            f"Input directory not found: {input_dir}"
        )

    # Determine which files to process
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

    # Process each file
    for file_path in files:

        sample_csv(
            file_path=file_path,
            output_dir=output_dir,
            num_first_last=args.num_first_last,
            num_middle=args.num_middle,
            random_state=args.seed
        )

    print("\nFinished!")

if __name__ == "__main__":
    main()
