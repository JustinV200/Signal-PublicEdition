/* blip.js: the text blip the dialogue box makes while typing, a short square
   beep built with Web Audio (no sound files). Browsers only allow sound after
   the viewer has clicked or pressed a key, so the audio starts on the first
   one; until then blips are silent. S toggles sound (controls.js). */
(function (C) {
  "use strict";

  const PITCH_HZ = 620;
  const LENGTH_S = 0.035;
  const VOLUME = 0.04;

  let audio = null;
  let isOn = true;

  /** Make the audio context on the viewer's first gesture (an autoplay rule). */
  function unlock() {
    if (audio || !window.AudioContext) return;
    audio = new AudioContext();
  }

  /** One blip, if sound is on and allowed. */
  function play() {
    if (!audio || !isOn || audio.state !== "running") return;
    const tone = audio.createOscillator();
    const gain = audio.createGain();
    tone.type = "square";
    tone.frequency.value = PITCH_HZ;
    gain.gain.value = VOLUME;
    tone.connect(gain).connect(audio.destination);
    tone.start();
    tone.stop(audio.currentTime + LENGTH_S);
  }

  /** Switch the blips on or off. */
  function toggle() {
    isOn = !isOn;
  }

  document.addEventListener("pointerdown", unlock, { once: true });
  document.addEventListener("keydown", unlock, { once: true });

  C.blip = { play, toggle };
})(window.Chamber = window.Chamber || {});
