//! Command-line parsing: the sidecar takes exactly `--state-file <PATH>`.
//! No secret ever travels in argv, so there is nothing else to accept.

use std::path::PathBuf;

/// One-line usage text, printed on any argv mistake.
pub const USAGE: &str = "usage: signal-iroh-sidecar --state-file <PATH>";

/// Parse argv (without the program name) into the state file path.
///
/// Errors with the usage line when the flag is missing, repeated, unknown or
/// has extra arguments around it.
pub fn parse_args(args: impl Iterator<Item = String>) -> Result<PathBuf, String> {
    let args: Vec<String> = args.collect();
    match args.as_slice() {
        [flag, path] if flag == "--state-file" && !path.is_empty() => Ok(PathBuf::from(path)),
        _ => Err(USAGE.to_string()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(items: &[&str]) -> Result<PathBuf, String> {
        parse_args(items.iter().map(|s| s.to_string()))
    }

    #[test]
    fn only_the_exact_form_is_accepted() {
        assert_eq!(
            parse(&["--state-file", "a.json"]),
            Ok(PathBuf::from("a.json"))
        );
        for bad in [
            vec![],
            vec!["--state-file"],
            vec!["--state-file", "a", "b"],
            vec!["--other", "a"],
            vec!["a.json"],
            vec!["--state-file", ""],
        ] {
            assert!(parse(&bad).is_err(), "{bad:?}");
        }
    }
}
