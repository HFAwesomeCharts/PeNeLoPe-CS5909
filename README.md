# PeNeLoPe
A set of philanthropy-related NLP scripts

---

# Processing Instructions

---

## 1. Gather raw data

### Prerequisite CSV data files

You will need to have these files in hand to process data for PeNeLoPe:

* SEC board names CSV file (from PIPPBoardOverlap)
* 501c3 990 board names CSV file (from PIPPBoardOverlap)
* FEC 527 committee, candidate, and individual donation CSV files (from PIPP527s)
* IRS 527 Form 8872, Schedule A contributor, and Schedule B expenditure CSV files (from PIPP527s)
* Private foundation grants CSV file (Area 990)
* 501c3 Parts 0, I, VIII (Area 990)
* Columbus survey participants (Candid) 

### Run custom settings for some files as needed

You'll need to use custom settings for some of the tables in this project. 

For 501c3s, run Shapeshifter on the c3 basic JSON files (%_All501c3s_basic_0_i_viii) using this custom project settings file:

```
r"..\..\PeNeLoPe\project_settings\output_columns_penelope_990_basic.csv
```

Use these settings in Shapeshifter:

```
json_start_name = "[timestamp]_All501c3s_basic_0_i_viii"
output_cols_file = "output_columns_penelope_990_basic"
custom_output_file_term = "c3s_0_i_viii_penelope"
json_directory = r"..\..\..\Documents\Work\IPS\Area 990\Data Sources\Nonprofits"
project_settings_directory = "..\..\PeNeLoPe\project_settings"
output_directory = "..\output"
return_type = "990"
repeating_group = False
repeating_group_type = None
use_filing_window_filter = True
filing_window_filter = 29  # 2 years + 5 Months (May 1)
separate_output_by_year = True
years = ["2020", "2021", "2022", "2023", "2024"]
use_bmf = True
```

Move the output files into the \data\raw_data\ directory.

For 501c3 trustees, run Shapeshifter on the c3 trustee JSON files (%_All501c3s_trustees) using this custom project settings file:

```
r"..\..\PeNeLoPe\project_settings\output_columns_penelope_basic_nonprofit.csv
```

Use these settings in Shapeshifter:

```
json_start_name = "[timestamp]_All501c3s_trustees"
output_cols_file = "output_columns_penelope_990_trustees"
custom_output_file_term = "c3s_trustees_penelope"
json_directory = r"..\..\..\Documents\Work\IPS\Area 990\Data Sources\Nonprofits"
project_settings_directory = "..\..\PeNeLoPe\project_settings"
output_directory = "..\output"
return_type = "990"
repeating_group = True
repeating_group_type = "990 trustees"
use_filing_window_filter = True
filing_window_filter = 29  # 2 years + 5 Months (May 1)
separate_output_by_year = True
years = ["2020", "2021", "2022", "2023", "2024"]
use_bmf = False
```

Move the output files into the \data\raw_data\ directory.

---

### Create narrow versions of all raw CSV files with only needed columns

This step will take the raw CSV data files for each table and format them into smaller files with only the columns needed for matching. Run this notebook:

```
\notebooks\create_narrow_csv_files.jpynb
```

The output files will go into the \data\narrow_csvs\ directory.

---

### Create close reading samples

Run this script: 

```
\scripts\create_close_reading_samples.py
```

Use this way: 

```
Arguments:

    INPUT_DIR	        Where the original CSV files live
    OUTPUT_DIR	        Where sampled files will go
    FILE_TO_PROCESS	    A specific filename, or None for all files
    NUM_FIRST_LAST      Number of records from the beginning AND end
    NUM_MIDDLE  	    Number of random records from the middle
    RANDOM_STATE	    Seed for randomization

Use:

    python create_close_reading_samples.py --input-dir "../data/narrow_csvs" --output-dir "../data/close_reading_csvs" --file all --num-first-last 25 --num-middle 150 --seed 17

    python create_close_reading_samples.py --file directors.csv --num-middle 300

    python create_close_reading_samples.py --help 
```

By default, the output files will go into the \data\close_reading_csvs\ directory.

### Preprocess the narrow CSVs

Run this script: 

```
\scripts\penelope_preprocessing.py
```

Use this way: 

```
Arguments:

    INPUT_DIR	        Where the narrow CSV files live
    OUTPUT_DIR	        Where preprocessed files will go
    FILE_TO_PROCESS	    A specific filename, or None for all files

Use:

    python penelope_preprocessing.py --input-dir "../data/narrow_csvs" --output-dir "../data/preprocessed_csvs"

    python penelope_preprocessing.py --file directors.csv --num-middle 300

    python penelope_preprocessing.py --help
```

By default, the output files will go into the \data\preprocessed_csvs\ directory.

### Match the preprocessed CSVs

#### Match the corporate and charity board members

Run this script: 

```
\scripts\penelope_match_boards.py
```

Use this way: 

```
Arguments:

    INPUT_DIR	        Where the narrow CSV files live
    OUTPUT_DIR	        Where preprocessed files will go
    SEC_FILE            The SEC board members preprocessed file
    C3_FILE            The SEC board members preprocessed file

Use:

    python penelope_match_boards.py --input-dir "../data/preprocessed_csvs" --output-dir "../data/matched_csvs" --sec-file "SEC_board_formatted_2020_2024_preprocessed.csv" --c3-file "c3_trustee_formatted_2020_2024_preprocessed.csv"

    python penelope_match_boards.py --help 
```

By default, the output files will go into the \data\matched_csvs\ directory.

### Pull sample files for manually validating the match processes

Run this script: 

```
\scripts\create_match_validation_samples.py
```

Use this way: 

```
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
```

By default, the output files will go into the \data\match_validation_csvs\ directory.

