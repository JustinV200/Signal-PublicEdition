// How far the stacked list was scrolled when a pane took its place. Module-level like the rest
// of the nav state, so a visit to another tab doesn't lose it.

let top = 0;

export const noteListScroll = (scrollTop: number): void => {
  top = scrollTop;
};

export const listScroll = (): number => top;
