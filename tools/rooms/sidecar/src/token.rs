//! The per-process control token: made from OS randomness, compared in constant time.

use subtle::ConstantTimeEq;

/// Number of random bytes in a token (64 hex characters).
const TOKEN_BYTES: usize = 32;

/// Make a fresh token: 32 random bytes as lowercase hex.
///
/// Panics only if the OS has no randomness source, which is unrecoverable.
pub fn new_token() -> String {
    let mut bytes = [0u8; TOKEN_BYTES];
    getrandom::fill(&mut bytes).expect("OS randomness unavailable");
    data_encoding::HEXLOWER.encode(&bytes)
}

/// Compare a presented token with the expected one in constant time.
/// A length mismatch is rejected up front (lengths are not secret).
pub fn token_matches(given: &[u8], expected: &[u8]) -> bool {
    given.len() == expected.len() && bool::from(given.ct_eq(expected))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_64_hex_and_compare_exactly() {
        let token = new_token();
        assert_eq!(token.len(), 64);
        assert!(
            token
                .bytes()
                .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
        );
        assert!(token_matches(token.as_bytes(), token.as_bytes()));
        assert!(!token_matches(&token.as_bytes()[1..], token.as_bytes()));
        assert!(!token_matches(b"x", token.as_bytes()));
    }
}
