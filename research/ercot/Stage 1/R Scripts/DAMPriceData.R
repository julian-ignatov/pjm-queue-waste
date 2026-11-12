# Load the Excel package
library(readxl)

# Point R to the main folder that contains all of your ERCOT DAM folders
price_folder <- Sys.getenv("ERCOT_PRICE_DIR", here::here("data/raw/ercot_prices"))

# Find every .xlsx file inside that folder and all subfolders
price_files <- list.files(
  price_folder,
  pattern = "\\.xlsx$",
  full.names = TRUE,
  recursive = TRUE
)

# Check which Excel files R found
price_files

# Check how many annual workbooks R found
length(price_files)


# Create a function that:
# 1. takes one ERCOT annual workbook
# 2. finds every monthly sheet in it
# 3. reads every sheet
# 4. combines the sheets into one data frame
read_ercot_workbook <- function(file) {
  
  # Get the monthly sheet names such as Jan, Feb, Mar, etc.
  sheets <- excel_sheets(file)
  
  # Read every sheet in this workbook
  monthly_sheets <- lapply(
    sheets,
    function(sheet_name) {
      read_excel(
        file,
        sheet = sheet_name
      )
    }
  )
  
  # Combine all months from this workbook
  do.call(rbind, monthly_sheets)
}


# Read every annual ERCOT workbook
all_price_years <- lapply(
  price_files,
  read_ercot_workbook
)

# Combine 2019 through 2026 into one large dataset
price_all <- do.call(
  rbind,
  all_price_years
)


# Confirm the full date range was loaded
range(
  as.Date(
    price_all$`Delivery Date`,
    format = "%m/%d/%Y"
  )
)

# Check the number of rows
nrow(price_all)


# Keep only the ERCOT North Hub
north_all <- price_all[
  price_all$`Settlement Point` == "HB_NORTH",
]


# Create a YYYY-MM month variable
north_all$month <- format(
  as.Date(
    north_all$`Delivery Date`,
    format = "%m/%d/%Y"
  ),
  "%Y-%m"
)


# Calculate the average Day-Ahead Market price for each month
monthly_price <- aggregate(
  `Settlement Point Price` ~ month,
  data = north_all,
  FUN = mean,
  na.rm = TRUE
)

# Rename the price column
names(monthly_price)[2] <- "avg_dam_price"


# View the first monthly observations
head(monthly_price)

# View the most recent monthly observations
tail(monthly_price)

# Check the complete monthly date range
range(monthly_price$month)

# Check how many months were created
nrow(monthly_price)