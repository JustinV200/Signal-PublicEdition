/* model.js: turns a council transcript (transcript-schema.md) into a flat list
   of "beats", the single steps the show plays one after another. Pure data, no
   DOM. Partial transcripts are fine: phases that aren't there yet add no beats. */
(function (C) {
  "use strict";

  // Phase names in show order, with the label shown in the top bar and agenda.
  const PHASES = [
    ["convene", "The question"],
    ["rollcall", "Roll call"],
    ["openings", "Opening statements"],
    ["debate", "Debate and proposals"],
    ["votes", "The vote"],
    ["tally", "Instant-runoff tally"],
    ["president", "The President decides"],
    ["final", "Final ruling"],
  ];
  const MAX_SESSIONS = 3; // a veto in the last session is final (SKILL.md step 6)
  // What the bubble shows before the full statement: the member's own headline,
  // or failing that their own first sentence. Never a paraphrase.
  const HEADLINE_LABEL = "Headline (author)";
  const FALLBACK_LABEL = "Opening line";
  const FALLBACK_MAX_CHARS = 140;
  // The first sentence end at least this far in, so "Sen." or "m1." alone isn't a sentence.
  const FIRST_SENTENCE = /^[\s\S]{20,}?[.!?](?=\s|$)/;
  // The transcript tags a gallery remark with the step it came before.
  const REMARK_PHASE = { openings: "openings", rebuttals: "debate", votes: "votes", president: "president" };

  /** `value` if it is an array, else an empty one (fields may be absent). */
  function list(value) {
    return Array.isArray(value) ? value : [];
  }

  /** Lookup tables for a transcript: members and proposals by id. */
  function indexTranscript(transcript) {
    const members = new Map();
    const proposals = new Map();
    list(transcript && transcript.members).forEach(function (member, seat) {
      members.set(member.id, Object.assign({ seat: seat }, member));
    });
    list(transcript && transcript.sessions).forEach(function (session) {
      list(session.proposals).forEach(function (proposal) {
        proposals.set(proposal.id, Object.assign({ session: session.n }, proposal));
      });
    });
    return { members: members, proposals: proposals };
  }

  /** The first sentence of `text`, cut on a word boundary at about FALLBACK_MAX_CHARS. */
  function openingLine(text) {
    const flat = String(text || "").trim();
    const match = flat.match(FIRST_SENTENCE);
    const sentence = match ? match[0] : flat;
    if (sentence.length <= FALLBACK_MAX_CHARS) return sentence;
    const cut = sentence.slice(0, FALLBACK_MAX_CHARS);
    return cut.slice(0, Math.max(cut.lastIndexOf(" "), 1)) + "…";
  }

  /** The caption for an opening or rebuttal entry, as { label, text }. */
  function captionOf(entry) {
    const headline = typeof entry.headline === "string" ? entry.headline.trim() : "";
    if (headline) return { label: HEADLINE_LABEL, text: headline };
    return { label: FALLBACK_LABEL, text: openingLine(entry.text) };
  }

  /** Every beat of one congress session, in show order. */
  function sessionBeats(session) {
    const n = session.n;
    const beats = [];
    const add = function (kind, phase, id, data) {
      beats.push(Object.assign({ key: n + ":" + kind + ":" + id, kind: kind, phase: phase, session: n }, data));
    };
    const addRemarks = function (before) {
      list(session.remarks).forEach(function (remark, i) {
        if (remark.before === before) add("remark", REMARK_PHASE[before], i, { text: remark.text });
      });
    };
    add("session", "openings", "start", {});
    addRemarks("openings");
    list(session.openings).forEach(function (o) {
      add("opening", "openings", o.member, { member: o.member, text: o.text, caption: captionOf(o) });
    });
    addRemarks("rebuttals");
    addDebate(session, add);
    addRemarks("votes");
    list(session.votes).forEach(function (v) {
      add("vote", "votes", v.member, { member: v.member, ranking: list(v.ranking), text: v.reason });
    });
    list(session.runoff).forEach(function (round) {
      add("runoff", "tally", round.round, { round: round, text: round.tiebreak ? round.tiebreak.reason : "" });
    });
    if (session.resolution) {
      const winner = list(session.proposals).find(function (p) { return p.id === session.resolution.proposal; });
      add("resolution", "tally", "won", { proposal: session.resolution.proposal, text: winner ? winner.text : "" });
    }
    addRemarks("president");
    if (session.president) {
      add("decision", "president", "call", { decision: session.president.decision, text: session.president.reason });
    }
    return beats;
  }

  /** Debate beats: each member's rebuttal, then the proposal that member filed. */
  function addDebate(session, add) {
    const unfiled = list(session.proposals).slice();
    const file = function (proposal) {
      unfiled.splice(unfiled.indexOf(proposal), 1);
      add("proposal", "debate", proposal.id, { member: proposal.author, proposal: proposal, text: proposal.text });
    };
    list(session.rebuttals).forEach(function (r) {
      const data = { member: r.member, targets: list(r.targets), text: r.text, caption: captionOf(r) };
      add("rebuttal", "debate", r.member, data);
      unfiled.filter(function (p) { return p.author === r.member; }).forEach(file);
    });
    unfiled.slice().forEach(file); // proposals whose author gave no rebuttal
  }

  /** The whole show: question, roll call, each session, then the final ruling. */
  function buildBeats(transcript) {
    if (!transcript) return [];
    const beats = [{ key: "0:question", kind: "question", phase: "convene", session: 0, text: transcript.question }];
    list(transcript.members).forEach(function (member) {
      // `text` is only what the roll-call card shows, so the player can time the beat.
      const text = member.philosophy + " " + member.seat_role;
      beats.push({ key: "0:rollcall:" + member.id, kind: "rollcall", phase: "rollcall", session: 0, member: member.id, text: text });
    });
    const sessions = list(transcript.sessions);
    sessions.forEach(function (session) { beats.push.apply(beats, sessionBeats(session)); });
    if (transcript.final) {
      const lastSession = sessions.length ? sessions[sessions.length - 1].n : 0;
      beats.push({ key: "final", kind: "final", phase: "final", session: lastSession, final: transcript.final, text: transcript.final.text });
    }
    return beats;
  }

  /** Label of a phase name, e.g. "votes" -> "The vote". */
  function phaseLabel(phase) {
    const found = PHASES.find(function (entry) { return entry[0] === phase; });
    return found ? found[1] : phase;
  }

  /** Identity of the phase a beat belongs to (the same phase in another session differs). */
  function phaseKey(beat) {
    return beat.session + ":" + beat.phase;
  }

  C.model = { MAX_SESSIONS, indexTranscript, buildBeats, phaseLabel, phaseKey };
})(window.Chamber = window.Chamber || {});
