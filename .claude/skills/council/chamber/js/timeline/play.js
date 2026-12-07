/* play.js: the timeline player. Holds which beat is showing, times each beat
   by how long its text takes to read, and handles play/pause, speed and jumps.
   It knows nothing about drawing: it calls onChange when the beat (or the
   waiting state) changes and onProgress as the current beat's time runs. */
(function (C) {
  "use strict";

  const MS_PER_WORD = 210; // unhurried reading pace at 1x
  const MAX_BEAT_MS = 45000;
  // A timer, not requestAnimationFrame: the show must also keep time where no
  // frames are drawn (a background tab, a headless screenshot).
  const TICK_MS = 40;
  // Time on screen before any reading time is added, by kind of beat.
  const BASE_MS = {
    question: 4000, rollcall: 3500, session: 3500, remark: 3500, opening: 2500, rebuttal: 2500,
    proposal: 2500, vote: 4500, runoff: 5000, resolution: 4000, decision: 6000,
  };

  /**
   * How long a beat stays up at 1x: a base plus reading time for what is shown,
   * which is only the caption of an opening or rebuttal unless full statements
   * are open. The final ruling stays until the viewer moves on.
   */
  function beatMs(beat, isFullText) {
    if (beat.kind === "final") return Infinity;
    const shown = beat.caption && !isFullText ? beat.caption.text : beat.text;
    const words = String(shown || "").split(/\s+/).filter(Boolean).length;
    return Math.min(MAX_BEAT_MS, (BASE_MS[beat.kind] || BASE_MS.opening) + words * MS_PER_WORD);
  }

  /** Index of the first beat of the phase after the one at `index` (or the last beat). */
  function nextPhaseIndex(beats, index) {
    const key = C.model.phaseKey(beats[index]);
    const next = beats.findIndex(function (beat, i) { return i > index && C.model.phaseKey(beat) !== key; });
    return next >= 0 ? next : beats.length - 1;
  }

  /** Index of the first beat of the phase holding `index`. */
  function phaseStart(beats, index) {
    const key = C.model.phaseKey(beats[index]);
    let start = index;
    while (start > 0 && C.model.phaseKey(beats[start - 1]) === key) start -= 1;
    return start;
  }

  /** Start of this phase, or of the previous phase when already at the start. */
  function prevPhaseIndex(beats, index) {
    const start = phaseStart(beats, index);
    return start < index || start === 0 ? start : phaseStart(beats, start - 1);
  }

  /** Where the beat now showing sits in a new beat list (same key, else same index, clamped). */
  function relocate(newBeats, oldBeats, index) {
    const current = oldBeats[index];
    const found = current ? newBeats.findIndex(function (beat) { return beat.key === current.key; }) : -1;
    return Math.max(0, Math.min(found >= 0 ? found : index, newBeats.length - 1));
  }

  /**
   * Create the player.
   * onChange(): the beat or waiting state changed; redraw from player.state.
   * onProgress(share): 0..1 through the current beat's time.
   * state.isDone means the last beat's time has run out and nothing follows yet.
   * state.isFullText means openings and rebuttals show their full statement.
   * Returns { state, setBeats, next, prev, nextPhase, prevPhase, toLatest, goTo,
   * restart, toggle, pause, setSpeed, setFullText }. The jumps do nothing until
   * beats are set.
   */
  function createPlayer(onChange, onProgress) {
    const state = { beats: [], index: 0, isPlaying: true, speed: 1, elapsedMs: 0, isDone: false, isFullText: false };
    let lastTickAt = performance.now();

    function goTo(index) {
      if (!state.beats.length) return;
      state.index = Math.max(0, Math.min(index, state.beats.length - 1));
      state.elapsedMs = 0;
      state.isDone = false;
      onProgress(0);
      onChange();
    }

    /** Move on from the current beat; at the end of an unfinished council, start waiting. */
    function finishBeat() {
      if (!state.beats.length) return;
      if (state.index < state.beats.length - 1) return goTo(state.index + 1);
      if (state.beats[state.index].kind === "final" || state.isDone) return;
      state.isDone = true;
      onChange();
    }

    /** Runs every TICK_MS. A long gap (sleep, throttled tab) ends at most the current beat. */
    function onTick() {
      const now = performance.now();
      const elapsed = now - lastTickAt;
      lastTickAt = now;
      const beat = state.beats[state.index];
      if (!beat || !state.isPlaying || state.isDone) return;
      state.elapsedMs += elapsed * state.speed;
      const duration = beatMs(beat, state.isFullText);
      onProgress(Math.min(1, state.elapsedMs / duration));
      if (state.elapsedMs >= duration) finishBeat();
    }

    /** Swap in a new beat list (live update). A waiting show moves on to what arrived. */
    function setBeats(beats) {
      const wasWaiting = state.isDone;
      state.index = relocate(beats, state.beats, state.index);
      state.beats = beats;
      if (wasWaiting && state.index < beats.length - 1) return goTo(state.index + 1);
      onChange();
    }

    setInterval(onTick, TICK_MS);
    return {
      state: state,
      setBeats: setBeats,
      goTo: goTo,
      next: finishBeat,
      prev: function () { goTo(state.index - 1); },
      nextPhase: function () { if (state.beats.length) goTo(nextPhaseIndex(state.beats, state.index)); },
      prevPhase: function () { if (state.beats.length) goTo(prevPhaseIndex(state.beats, state.index)); },
      toLatest: function () { goTo(state.beats.length - 1); },
      restart: function () { state.isPlaying = true; goTo(0); },
      toggle: function () { state.isPlaying = !state.isPlaying; onChange(); },
      pause: function () { state.isPlaying = false; onChange(); },
      setSpeed: function (speed) { state.speed = speed; onChange(); },
      setFullText: function (isFullText) { state.isFullText = isFullText; },
    };
  }

  C.play = { createPlayer };
})(window.Chamber = window.Chamber || {});
