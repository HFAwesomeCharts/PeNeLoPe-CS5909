# PeNeLoPe
A set of Philanthropy-related NLP matching scripts

## Processing Instructions

### 1. Gather raw data

#### Prerequisite CSV data files

You will need to have these files in hand to process data for PeNeLoPe:

* SEC board names CSV file (from PIPPBoardOverlap)
* 501c3 990 board names CSV file (from PIPPBoardOverlap)
* FEC 527 committee, candidate, and individual donation CSV files (from PIPP527s)
* IRS 527 Form 8872, Schedule A contributor, and Schedule B expenditure CSV files (from PIPP527s)
* Private foundation grants CSV file (Area 990)
* 501c3 Parts 0, I, VIII (Area 990)
* Columbus survey participants (Candid)

Example templates of the structure these CSV files need to have are stored in this folder:

```
PeNeLoPe\data\raw_data_template_csvs\
```

Store the raw data files in a directory at:

```
\data\raw_data_csvs\
```

Or where ever is convenient for your storage system. You'll just have to make sure that the downstream notebooks that read these files points to the correct directories where your raw data files are located.

### 2. Create narrow versions of all raw CSV files with only needed columns

This step will take the raw CSV data files for each table and format them into smaller files with only the columns needed for matching. Run this notebook:

```
\notebooks\create_narrow_csv_files.jpynb
```

The output files will go into this directory:

```
\data\narrow_csvs\
```

### 3. Create close reading samples

Create your close reading samples by running this script: 

```
\scripts\create_close_reading_samples.py
```

Set these arguments of the script appropriately: 

```
Arguments:

    INPUT_DIR	        Where the original CSV files live
    OUTPUT_DIR	        Where sampled files will go
    FILE_TO_PROCESS	    A specific filename, or None for all files
    NUM_FIRST_LAST      Number of records from the beginning AND end
    NUM_MIDDLE  	    Number of random records from the middle
    RANDOM_STATE	    Seed for randomization
```

Some example prompts for this script:

```
    python create_close_reading_samples.py --input-dir "../data/narrow_csvs" --output-dir "../data/close_reading_csvs" --file all --num-first-last 25 --num-middle 150 --seed 17

    python create_close_reading_samples.py --file directors.csv --num-middle 300

    python create_close_reading_samples.py --help 
```

I used 300 samples for my final class project. By default, the output files will be saved into the \data\close_reading_csvs\ directory.

### 4. Close read the CSVs

And take notes about what has to happen in preprocessing and matching! Once you have done that, incorporate the new criteria into the preprocessing and matching scripts described below (\scripts\penelope_preprocessing.py and \scripts\penelope_matching.py).

### 5. Preprocess the narrow CSVs

Once you have incorporated the steps you came up with from close reading, run the preprocessing script: 

```
\scripts\penelope_preprocessing.py
```

Set these arguments of the script appropriately: 

```
Arguments:

    INPUT_DIR	        Where the narrow CSV files live
    OUTPUT_DIR	        Where preprocessed files will go
    FILE_TO_PROCESS	    A specific filename, or None for all files
```

Some example prompts for this script:

```
    python penelope_preprocessing.py --input-dir "../data/narrow_csvs" --output-dir "../data/preprocessed_csvs"

    python penelope_preprocessing.py --file directors.csv --num-middle 300

    python penelope_preprocessing.py --help
```

By default, the output files will go into the \data\preprocessed_csvs\ directory.

### 6. Match the preprocessed CSVs with permissive thresholds and match settings

Once you have incorporated the matching steps you came up with from close reading, run the matching script for the pair of data tables you want to match, using permissive thresholds (like 50%) and match settings (I used just baseline exact match, fuzzy match with WRatio scorer, and blocking on state and year):

```
\scripts\penelope_matching.py
```

Set these arguments of the script appropriately: 

```
Arguments:

    INPUT_DIR	        Where the narrow CSV files live
    OUTPUT_DIR	        Where preprocessed files will go
    SEC_FILE            The SEC board members preprocessed file
    C3_FILE            The SEC board members preprocessed file

Some example prompts for this script:

    python penelope_matching.py --match-pair trustees --input-dir "..\data\match_test_csvs" --target-file c3_trustee_targets_match_test.csv --candidate-file SEC_board_formatted_2020_2024_preprocessed.csv --match-threshold 0.001 --length-threshold 0.7 --year 2024 --run-suffix board_title

    python penelope_matching.py --match-pair 527_committees --input-dir "..\data\match_test_csvs" --target-file FEC_cmte_targets_match_test.csv --candidate-file IRS_8872_formatted_2020_2024_preprocessed.csv --match-threshold 0.001 --length-threshold 0.7 --year 2024 --run-suffix token_sort_ratio

```

By default, the output files will go into the \data\matched_csvs\ directory.

### 7. Pull sample files for manually validating the match processes

Run this script: 

```
\scripts\create_match_validation_samples.py
```

Set these arguments of the script appropriately: 

```
Arguments:

    INPUT_DIR	        Where the original CSV files live
    OUTPUT_DIR	        Where sampled files will go
    FILE_TO_PROCESS	    A specific filename, or None for all files
    NUM_FIRST_LAST      Number of records from the beginning AND end
    NUM_MIDDLE  	    Number of random records from the middle
    RANDOM_STATE	    Seed for randomization
```

Some example prompts for this script:

```
    python create_match_validation_samples.py --input-dir "../data/matched_csvs" --output-dir "../data/match_validation_csvs" --file all --num-first-last 0 --num-middle 300 --seed 17

    python create_match_validation_samples.py --file directors.csv --num-middle 300

    python create_match_validation_samples.py --help 
```

I used 1000 records from the middle of the file for my final class project, and 0 records from the first and last rows. By default, the output files will go into the \data\match_validation_csvs\ directory.

### 8. Create gold ground-truth labeled data sets for tuning the match settings

#### Label the first-round matched records you just ran

First, label the sample matched records you just ran, giving them an actual_match column with values of TRUE, FALSE, or MAYBE. Look up as many of the MAYBEs as you can to resolve them as either TRUE or FALSE, if possible. Then re-run the match process with very permissive settings and thresholds on the sample data records you just ran. 

#### Create first-round gold target and candidate files from the matched records you just labeled

Run this notebook: 

```
\notebooks\create_gold_samples.jpynb
```

Make sure the input and output directories and file paths are correct for the labeled sample files you just created, as well as the full preprocessed files.

By default, the output files will go into the \data\match_test_csvs\ directory.

#### Re-run the match process on the first-round gold sample files you just created

Use your first-round gold sample files as your target files, and the full preprocessed candidate files as your candidate files. Run the match process on these target and candidate files with permissive thresholds and match settings as described in step 6.

#### Re-label the matching results

Label the sample gold matched records you just ran, giving them an actual_match column with values of TRUE, FALSE, or MAYBE. Look up as many of the MAYBEs as you can to resolve them as either TRUE or FALSE, if possible. Your gold target file will serve as your target file, your full preprocessed candidate file will serve as your candidate file, and these labeled matches will serve as your ground truth labels for match evaluation.

### 9. Test and tune your match settings

#### Play with match settings & different scenarios
Run your match process on the gold files in the previous set on as many scenarios and configurations as you want. Give them each a unique suffix. These files will go into the \data\matched_csvs\ directory by default. When you're done and are ready to evaluate their performance, move all the matched files into the \data\match_evaluation_csvs\ directory.

#### Run evaluation metrics on the matching trials you just ran

Run this script: 

```
\scripts\evaluate_matches.py
```

Set these arguments of the script appropriately: 

```
Arguments:

    python evaluate_matches.py \\
        --matched  path/to/matched_records.csv \\
        --gold     path/to/gold_labeled.csv \\
        --run-name boards_baseline_2024 \\
        --out-dir  results/
```

Some example prompts for this script:

```
    python evaluate_matches.py --matched "../data/matched_csvs/matched_board_members_2024_baseline.csv" --gold "../data/matched_board_members_2024_gold_labeled.csv" --run-name boards_baseline_2024 --out-dir "../data/match_evaluation_csvs" --threshold 0.85
```

This script will generate evaluation metrics like TP, TN, FP, FN, accuracy, precision, recall, and F1, and will dump them into CSV files. By default, the output files will go into the \data\match_validation_csvs\ directory.

#### Pull all those evaluation metrics into a single CSV and plot metrics on all of them

Run this notebook: 

```
\notebooks\compare_match_evaluations.jpynb
```

Make sure you set the input file paths correctly for your test runs. This notebook will pull in the key metrics CSV files from all your evaluation runs so you can look at them, and it will also create small multiple plots of confusion matrices, precision-recall curves, and precision/recall/f1 threshold sweeps. It will output the plots into the \figures\ directory.

### 10. Match the full files with the optimal match settings

Once you have completed this whole process and are happy with your optimal match settings, re-run the matching process, using those settings and threshold, using the full preprocessed target and candidate files. The matched records will output into the \data\matched_csvs\ directory.

### 11. Optional: run analysis on your matched & full target reecords (if available)

I have created play notebooks to do exploratory analysis on three test data sets. They are located here:

```
    example_boards_analysis.jpynb (Does descrpitive analysis by gender and clustering on board qualifications)

    example_committees_analysis.jpynb (does descriptive analysis on committee type and TF-IDF on committee name)

    example_grants_analysis.jpynb (does descriptive distribution of assets, staff, and trustees and UMAP clustering of a BERTopic topic model on grant purpose)
```
