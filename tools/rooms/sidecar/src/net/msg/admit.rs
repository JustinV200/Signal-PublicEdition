//! Who may talk to us: the admitted node ids and whether hellos stay open.

use std::sync::RwLock;

use iroh::PublicKey;

use crate::api_msg::AdmitSet;

/// The current admission set. Starts empty with hellos open.
pub struct Admission(RwLock<AdmitSet>);

impl Default for Admission {
    fn default() -> Admission {
        Admission(RwLock::new(AdmitSet {
            ids: Default::default(),
            hello_open: true,
        }))
    }
}

impl Admission {
    /// Swap in a new set (the full list every time, not a delta).
    pub fn replace(&self, set: AdmitSet) {
        // A poisoned lock still holds a whole set (replace never leaves half of one).
        *self.0.write().unwrap_or_else(|e| e.into_inner()) = set;
    }

    /// True when `id` may send us requests.
    pub fn is_admitted(&self, id: &PublicKey) -> bool {
        self.0
            .read()
            .unwrap_or_else(|e| e.into_inner())
            .ids
            .contains(id)
    }

    /// True when `id` may fetch our hello: hellos are open, or it is admitted.
    pub fn may_hello(&self, id: &PublicKey) -> bool {
        let set = self.0.read().unwrap_or_else(|e| e.into_inner());
        set.hello_open || set.ids.contains(id)
    }
}
