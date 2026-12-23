// Links the mock's Home Needs you list and the Job hunt page's questions: both read the same set
// of answered question ids, so answering one in either place removes it from both (as the real
// console does through the brief's wait). Used by needsyou/mock-needs-you.mjs and
// toolpages/desk/jobhunt-questions/mock-jobhunt-questions.mjs. In memory only.

/** The question ids (`q-00000000a1`) answered since the mock started. */
export const answered = new Set();

/** Records that question `qid` was answered (from Home or from the page). */
export function markAnswered(qid) {
  answered.add(qid);
}
