if (!requireNamespace("irace", quietly = TRUE)) {
  stop("Package 'irace' is not installed. Run: Rscript scripts_irace/install-irace.R")
}

scenario <- irace::readScenario(filename = "irace/scenario.txt")

project_root <- normalizePath(".", winslash = "/", mustWork = TRUE)
raw_lines <- readLines("irace/scenario.txt", warn = FALSE)
raw_lines <- raw_lines[grepl("^[[:space:]]*[A-Za-z]+[[:space:]]*=", raw_lines)]
raw <- list()
for (line in raw_lines) {
  key <- trimws(sub("=.*$", "", line))
  value <- trimws(sub("^[^=]*=", "", line))
  raw[[key]] <- gsub('^"|"$', "", value)
}
for (field in c("targetRunner", "parameterFile", "trainInstancesDir",
                "trainInstancesFile", "execDir", "logFile")) {
  if (!is.null(raw[[field]]) && nzchar(raw[[field]])) {
    scenario[[field]] <- normalizePath(file.path(project_root, raw[[field]]),
                                       winslash = "/", mustWork = FALSE)
  }
}
out_root <- Sys.getenv("IRACE_RCPMS_OUT_DIR", "irace-output")
if (!grepl("^(/|[A-Za-z]:)", out_root)) out_root <- file.path(project_root, out_root)
scenario$logFile <- normalizePath(file.path(out_root, basename(scenario$logFile)),
                                  winslash = "/", mustWork = FALSE)

for (field in c("targetRunner", "parameterFile", "trainInstancesDir",
                "trainInstancesFile")) {
  if (!file.exists(scenario[[field]])) {
    stop(sprintf("scenario$%s does not exist: %s", field, scenario[[field]]))
  }
}
train_names <- readLines(scenario$trainInstancesFile, warn = FALSE)
train_names <- train_names[nzchar(trimws(train_names))]
missing <- train_names[!file.exists(file.path(scenario$trainInstancesDir,
                                              train_names))]
if (length(missing) > 0) {
  stop(sprintf("%d training instances missing from %s, e.g. %s",
               length(missing), scenario$trainInstancesDir, missing[1]))
}
cat(sprintf("Calibration set: %d instances from %s\n",
            length(train_names), scenario$trainInstancesDir))
cat(sprintf("Target runner  : %s\n", scenario$targetRunner))
cat(sprintf("Log file       : %s\n", scenario$logFile))
dir.create(dirname(scenario$logFile), showWarnings = FALSE, recursive = TRUE)
recover_mode <- tolower(Sys.getenv("IRACE_RCPMS_RECOVER", "auto"))
recover_enabled <- !(recover_mode %in% c("0", "false", "fresh", "no", "none", "off"))
if (recover_enabled) {
  candidates <- list.files(dirname(scenario$logFile),
    pattern = "\\.Rdata$",
    full.names = TRUE
  )
  candidates <- candidates[!grepl("recovery-input-", basename(candidates))]
  if (length(candidates) > 0) {
    info <- file.info(candidates)
    source_file <- candidates[which.max(info$mtime)]
    stamp <- format(Sys.time(), "%Y%m%d-%H%M%S")
    recovery_file <- file.path(dirname(scenario$logFile), paste0("recovery-input-", stamp, ".Rdata"))
    file.copy(source_file, recovery_file, overwrite = TRUE)
    scenario$recoveryFile <- recovery_file
    cat("Recovering IRACE from:", recovery_file, "\n")
    cat("New IRACE logFile:", scenario$logFile, "\n")
  } else {
    cat("No previous IRACE .Rdata found; starting a fresh calibration.\n")
  }
}
tuned <- irace::irace(scenario = scenario)

dir.create(dirname(scenario$logFile), showWarnings = FALSE, recursive = TRUE)
tag <- sub("\\.Rdata$", "", basename(scenario$logFile))
out_dir <- dirname(scenario$logFile)
write.csv(tuned, file = file.path(out_dir, paste0(tag, "-best-configurations.csv")),
          row.names = FALSE)

flag_by_name <- list(
  population = "--population",
  elite_frac = "--elite-frac",
  local_passes = "--local-passes",
  smoothing = "--smoothing",
  min_prob = "--min-prob"
)

best <- tuned[1, , drop = FALSE]
args <- c()
for (name in names(flag_by_name)) {
  if (name %in% names(best)) {
    args <- c(args, flag_by_name[[name]], as.character(best[[name]][1]))
  }
}
writeLines(paste(args, collapse = " "),
           file.path(out_dir, paste0(tag, "-best-configuration.args")))
cat("Best CE-BCF args:", paste(args, collapse = " "), "\n")

