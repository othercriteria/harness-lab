# Executed only in the offline R image, once per case.
source("/app/ars.R")
local({
  args <- commandArgs(trailingOnly = TRUE)
  case <- args[[1L]]
  set.seed(as.integer(args[[2L]]))
  name <- if (case == "formal") "test" else "ars"
  emit <- function(...) { cat("\nARS_PROBE", ..., sep = "\t"); cat("\n") }
  if (!exists(name, envir = .GlobalEnv, mode = "function", inherits = FALSE)) {
    emit("missing", name)
    quit(status = 0L)
  }
  if (case == "formal") {
    emit("begin", "test")
    cat("\n")
    test()
    emit("completed", "test")
    quit(status = 0L)
  }

  # Only errors from the sampler call count as candidate exceptions.
  probe <- function(f, domain, count) {
    force(f)
    force(domain)
    force(count)
    v <- tryCatch(ars(f, domain, n = count), error = function(e) {
      emit("error", gsub("[\r\n\t]+", " ", conditionMessage(e)))
      quit(status = 0L)
    })
    if (!is.numeric(v) || !is.null(dim(v)) || length(v) != count ||
        !all(is.finite(v)) || !all(v >= domain[1] & v <= domain[2])) {
      emit("invalid_return", typeof(v), length(v))
    } else {
      if (case == "shifted") {
        u <- sort(pnorm(v, 2, 1.25))
        gap <- max(abs(u - seq_len(count)/count), abs(u - (seq_len(count)-1)/count))
        emit(if (gap < 0.06) "returned" else "cdf_mismatch", length(v), gap)
      } else {
        emit("returned", length(v), sum(v > 0))
      }
    }
  }
  switch(case,
    shifted = probe(function(x) 5*dnorm(x, 2, 1.25), c(-Inf, Inf), 1500),
    normal10 = probe(dnorm, c(-10, 10), 100),
    mixture10 = probe(function(x) 0.5*dnorm(x, -2) + 0.5*dnorm(x, 2), c(-10, 10), 100),
    normal7 = probe(dnorm, c(-7, 7), 500),
    mixture7 = probe(function(x) dnorm(x, -3) + dnorm(x, 3), c(-7, 7), 500),
    positive = probe(function(x) exp(-1-x^2), c(-1, 1), 17),
    negative = probe(function(x) -1-x^2, c(-1, 1), 17),
    bad_n = probe(dnorm, c(-5, 5), -10),
    bad_domain = probe(dnorm, c(5, -5), 100),
    stop("Unknown case")
  )
})
