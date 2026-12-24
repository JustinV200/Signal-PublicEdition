// The wire types of the owner's named managers (Settings > Named managers).

/** One manager the owner set up. */
export interface NamedManager {
  id: string;
  name: string;
  /** The model it starts on; null: the usual model for managers. */
  model: string | null;
  /** The folder it works in; null: Signal's own folder. */
  repo: string | null;
  /** The owner's extra starting instructions; may be empty. */
  instructions: string;
}

/** What Save sends: without an `id` it adds a manager, with one it replaces that manager. */
export type NamedManagerDraft = Omit<NamedManager, "id"> & { id?: string };

/** The list, and whether the file holding it is damaged. */
export interface NamedManagerList {
  managers: NamedManager[];
  isUnreadable: boolean;
  /** A damaged file has a good copy to put back. */
  hasLastGood: boolean;
}
