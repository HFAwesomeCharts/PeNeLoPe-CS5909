### Before creating narrow versions of the raw CSV files, run custom settings for some files in Shapeshifter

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
