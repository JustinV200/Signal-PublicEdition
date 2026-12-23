// The one rule that keeps old state off a new review: whatever was worked out or asked for
// remembers what it was made from, and counts only for that very thing.

/** A value that can only be had by naming what it was made from. */
export class Kept<Owner, Value> {
  readonly #owner: Owner;
  readonly #value: Value;

  constructor(owner: Owner, value: Value) {
    this.#owner = owner;
    this.#value = value;
  }

  /** The value when it was made from `owner`; null otherwise. */
  for(owner: Owner): Value | null {
    return this.#owner === owner ? this.#value : null;
  }
}
