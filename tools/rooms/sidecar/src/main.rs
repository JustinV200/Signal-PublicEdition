//! Binary entry: parse argv, start the tokio runtime, hand over to the library.

use signal_iroh_sidecar::{args::parse_args, run};

#[tokio::main(flavor = "multi_thread")]
async fn main() {
    let state_file = match parse_args(std::env::args().skip(1)) {
        Ok(path) => path,
        Err(usage) => {
            eprintln!("{usage}");
            std::process::exit(2);
        }
    };
    if let Err(error) = run(state_file).await {
        eprintln!("signal-iroh-sidecar: {error}");
        std::process::exit(1);
    }
}
