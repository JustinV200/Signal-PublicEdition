// Whether a key press is one deliberate Enter: a held key and a composing IME don't count.

export function isPlainEnter(event: {
  key: string;
  repeat: boolean;
  nativeEvent: { isComposing: boolean };
}): boolean {
  return event.key === "Enter" && !event.repeat && !event.nativeEvent.isComposing;
}
