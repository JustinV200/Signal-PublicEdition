// Linked repos and waiting agent shares (contract 4.4 and 4.5).
import { postRoom } from "../request";
import { count, linkedRepo, required, shareReview, text } from "../parse";

/** Links a repo folder to the room. */
export const linkRepo = (room: string, path: string) =>
  postRoom(room, "repo-link", { path }, (reply) => ({ repo: required(reply.repo, linkedRepo) }));

/** Unlinks a repo. */
export const unlinkRepo = (room: string, repo: string) => postRoom(room, "repo-unlink", { repo });

const repoRules = (room: string, body: object) =>
  postRoom(room, "repo-rules", body, (reply) => ({ repo: required(reply.repo, linkedRepo) }));

/** Sets what a linked repo shares, and shares it. */
export const setRepoRules = (
  room: string,
  body: { repo: string; branches: string[] | null; folders: string[] | null; exclude: string[] },
) => repoRules(room, { ...body, shared: true });

/** Stops sharing a repo; its rules stay. */
export const stopSharingRepo = (room: string, repo: string) =>
  repoRules(room, { repo, shared: false });

/** Reads a waiting file; the server remembers what it showed, for `allowShare`. */
export const reviewShare = (room: string, share: string) =>
  postRoom(room, "share-review", { share }, (reply) => ({
    review: required(reply, shareReview),
  }));

/** Shares a reviewed waiting file. */
export const allowShare = (room: string, share: string, sha256: string) =>
  postRoom(room, "share-answer", { share, allow: true, sha256 });

/** Refuses a waiting file. */
export const refuseShare = (room: string, share: string) =>
  postRoom(room, "share-answer", { share, allow: false });

/** Refuses every waiting file. */
export const refuseAllShares = (room: string) =>
  postRoom(room, "share-refuse-all", {}, (reply) => ({
    refused: count(reply.refused),
    failed: count(reply.failed),
  }));

/** Whether agents may share files. */
export const setShareSetting = (room: string, sharing: "on" | "ask" | "off") =>
  postRoom(room, "share-setting", { sharing }, (reply) => ({
    sharing: (["on", "ask", "off"] as const).find((v) => v === text(reply.sharing)) ?? null,
  }));
