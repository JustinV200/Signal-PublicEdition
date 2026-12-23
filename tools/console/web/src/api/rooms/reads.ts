// The rooms reads (contract 4.2), and the preview, which is a read sent as a POST. Each
// throws as `request()` does: UnauthorizedError on a 401, else an Error with the server's words.
import { errorMessage, fetchOrExplain, rejectUnauthorized, request, RequestError } from "../client";
import { isDict } from "../parseFields";
import { authHeaders } from "../token";
import {
  parseJoinState,
  parseListing,
  parsePeople,
  parsePreview,
  parseRoomDetail,
  parseRoomSkillReview,
  parseRoomTools,
  parseRoomsSettings,
  parseSummaryRead,
  parseThreadPage,
} from "./parse";
import { roomPath } from "./request";
import type {
  ActionPreview,
  JoinState,
  KnownPerson,
  RoomDetail,
  RoomPartName,
  RoomSkillReview,
  RoomTools,
  RoomsListing,
  RoomsSettings,
  SummaryRead,
  ThreadName,
  ThreadPage,
} from "./types";

/** A room's detail with exactly the asked parts present. */
export type DetailWith<P extends RoomPartName> = Pick<RoomDetail, "head"> &
  Required<Pick<RoomDetail, P>>;

/** The list, invites and joins. */
export async function getRooms(): Promise<RoomsListing> {
  return parseListing(await request("/api/rooms"));
}

/** `parts` may be empty: `head` always comes. */
export async function getRoom<P extends Exclude<RoomPartName, "head"> = never>(
  id: string,
  parts: readonly P[] = [],
  signal?: AbortSignal,
): Promise<DetailWith<P>> {
  const asked = ["head", ...parts].join(",");
  const raw = await request(roomPath(id, `?parts=${asked}`), undefined, signal);
  return parseRoomDetail(raw, parts) as DetailWith<P>;
}

/** A page of the chat or agent thread; `before` is an earlier page's `next`. */
export async function getThread(
  id: string,
  thread: ThreadName,
  before?: string,
  limit?: number,
  signal?: AbortSignal,
): Promise<ThreadPage> {
  const query = new URLSearchParams({ thread });
  if (before !== undefined) query.set("before", before);
  if (limit !== undefined) query.set("limit", String(limit));
  return parseThreadPage(await request(roomPath(id, `/thread?${query}`), undefined, signal));
}

/** The rooms-wide settings. */
export async function getRoomsSettings(): Promise<RoomsSettings> {
  return parseRoomsSettings(await request("/api/rooms/settings"));
}

/** Who could be invited to `room`. */
export async function getPeople(room: string): Promise<KnownPerson[]> {
  return parsePeople(await request(`/api/rooms/people?room=${encodeURIComponent(room)}`));
}

/** What the access picks choose from. */
export async function getRoomTools(): Promise<RoomTools> {
  return parseRoomTools(await request("/api/rooms/tools"));
}

/** Where a join stands. */
export async function getJoin(id: string): Promise<JoinState> {
  return parseJoinState(await request(roomPath(id, "/join")));
}

/** What you agree to before joining or opting in. */
export async function getSummary(id: string, purpose: "join" | "opt_in"): Promise<SummaryRead> {
  return parseSummaryRead(await request(roomPath(id, `/summary?for=${purpose}`)));
}

/** A room skill's files; an incomplete review has an empty digest. */
export async function getRoomSkill(id: string, name: string): Promise<RoomSkillReview> {
  const path = roomPath(id, `/skill?name=${encodeURIComponent(name)}`);
  return parseRoomSkillReview(await request(path));
}

/** What an action would do, for the in-place confirm. */
export async function previewAction(
  id: string,
  op: string,
  fields: object = {},
): Promise<ActionPreview> {
  return parsePreview(await request(roomPath(id, "/preview"), { op, fields }));
}

/** A waiting share's bytes, to save as a file. */
export async function getShareFile(id: string, share: string): Promise<Blob> {
  const path = roomPath(id, `/share-file?share=${encodeURIComponent(share)}`);
  const response = await fetchOrExplain(path, {
    credentials: "same-origin",
    headers: authHeaders(),
  });
  rejectUnauthorized(response);
  if (!response.ok) {
    const body: unknown = await response
      .clone()
      .json()
      .catch(() => null);
    throw new RequestError(await errorMessage(path, response), isDict(body) ? body : null);
  }
  return response.blob();
}
