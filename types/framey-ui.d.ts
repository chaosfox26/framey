/* The controls that load when a page first uses one: what they take and what can be set. Part of framey.d.ts. */

/** An item of a newer control. A plain word is its own id and label. */
type FrameyUiItem = FrameyUiListId | FrameyUiListItem;

interface FrameyUiDropdownOptions {
  label?: string;
  /** One with items of its own is a group. */
  items: (FrameyUiItem | { label: string; items: FrameyUiItem[] })[];
  value?: FrameyUiListId | null;
  placeholder?: string;
  disabled?: boolean;
  note?: string;
  onchange?: (value: FrameyUiListId) => void;
}

interface FrameyUiDropdown extends FrameyUiControl {
  label: string;
  note: string;
  value: FrameyUiListId | null;
  items: FrameyUiDropdownOptions["items"];
  placeholder: string;
}

interface FrameyUiTextCommon {
  label?: string;
  placeholder?: string;
  /** The most letters, or for a number the highest one. */
  max?: number;
  disabled?: boolean;
  note?: string;
  /** A cross beside the field that empties it. */
  clear?: boolean;
}

interface FrameyUiTextOptions extends FrameyUiTextCommon {
  kind?: "text" | "password";
  value?: string | null;
  /** More than one makes a field for longer text. */
  lines?: number;
  /** Returns what is wrong, in words for the person, or nothing. */
  check?: (value: string) => string | null | undefined | void;
  /** While the person types. */
  oninput?: (value: string) => void;
  /** Once, when they press Enter or leave the field, and only if it is right. */
  onchange?: (value: string) => void;
}

interface FrameyUiNumberOptions extends FrameyUiTextCommon {
  kind: "number";
  value?: number | null;
  min?: number;
  check?: (value: number | null) => string | null | undefined | void;
  oninput?: (value: number | null) => void;
  onchange?: (value: number | null) => void;
}

interface FrameyUiText<Value = string> extends FrameyUiControl {
  label: string;
  value: Value;
  placeholder: string;
  note: string;
}

interface FrameyUiProgressOptions {
  label?: string;
  /** Nothing, or no number, means: working, no idea how long. */
  value?: number | null;
  /** The value when it is done. 100 unless you say otherwise. */
  max?: number;
  note?: string;
}

interface FrameyUiProgress extends HTMLDivElement {
  label: string;
  value: number | null;
  max: number;
  note: string;
}

type FrameyUiSpinner = HTMLDivElement & { label: string };

interface FrameyUiTab {
  id?: FrameyUiListId;
  label: string;
  icon?: FrameyUiIcon;
  /** A small mark behind the name, such as 3. */
  badge?: string | number;
  disabled?: boolean;
  /** Draws what is inside, each time the tab is opened. */
  render: (box: HTMLDivElement) => void | Promise<void>;
}

interface FrameyUiTabsOptions {
  label?: string;
  items: FrameyUiTab[];
  value?: FrameyUiListId;
  onchange?: (value: FrameyUiListId) => void;
}

interface FrameyUiTabs extends HTMLDivElement {
  label: string;
  value: FrameyUiListId;
  items: FrameyUiTab[];
}

interface FrameyUiQuestion {
  title: string;
  text?: string;
  yes?: string;
  no?: string;
  /** For what cannot be undone: a red answer, and the focus on the other one. */
  danger?: boolean;
}

/** A small button in a row of `order`. */
interface FrameyUiRowButton {
  /** Read out, after the name of its row. */
  label: string;
  /** One of Framey's drawings by its name, such as "bin", or an element of your own. */
  icon: string | Element;
  disabled?: boolean;
  /** Told the id of its row. */
  onclick?: (id: FrameyUiListId) => unknown;
}

interface FrameyUiOrderOptions {
  label?: string;
  /** An item with `buttons` has those instead of the ones for all rows. */
  items: (
    FrameyUiListId | (Exclude<FrameyUiItem, FrameyUiListId> & { buttons?: FrameyUiRowButton[] })
  )[];
  /** At most two, in each row, before its arrows. */
  buttons?: FrameyUiRowButton[];
  /** The ids in their order. Ids that are gone are left out, new ones go to the end. */
  value?: FrameyUiListId[] | null;
  disabled?: boolean;
  note?: string;
  onchange?: (value: FrameyUiListId[]) => void;
}

interface FrameyUiOrder extends FrameyUiControl {
  label: string;
  note: string;
  value: FrameyUiListId[];
  items: FrameyUiOrderOptions["items"];
}

interface FrameyUiColorOptions {
  label?: string;
  /** Written as "#5585ff". */
  value?: string | null;
  /** What shows through can be chosen too: "#5585ff80". */
  alpha?: boolean;
  /** Your own colours instead of Framey's, and no mixing: "#5585ff" or {id: "#5585ff", label}. */
  items?: (string | { id: string; label?: string })[];
  disabled?: boolean;
  note?: string;
  onchange?: (value: string) => void;
}

type FrameyUiColor = FrameyUiControl & { label: string; value: string | null; note: string };

/** The name of one of Framey's drawings, such as "clock", or a picture or drawing of your own. */
type FrameyUiIcon = string | Node;
/** What stands at the end of a row: words, a control, or several. */
type FrameyUiEnd = string | number | Node | (string | number | Node)[];
type FrameyUiRender = (box: HTMLDivElement) => void | Promise<void>;
/** An address, or something that gives one later. */
type FrameyUiSource = string | Promise<string> | (() => string | Promise<string>);

interface FrameyUiRowOptions {
  label: string;
  note?: string;
  icon?: FrameyUiIcon;
  end?: FrameyUiEnd;
  disabled?: boolean;
  /** With it, the row itself can be pressed. */
  onclick?: (event: MouseEvent | KeyboardEvent) => void;
}

interface FrameyUiRow extends FrameyUiControl {
  label: string;
  note: string;
  icon?: FrameyUiIcon;
  end?: FrameyUiEnd;
}

type FrameyUiPartOptions = {
  label?: string;
  note?: string;
  busy?: boolean;
  render: FrameyUiRender;
};
/** Another `render` draws it anew. */
type FrameyUiPart = HTMLDivElement & Required<FrameyUiPartOptions>;

type FrameyUiPictureOptions = { label: string; src: FrameyUiSource; height?: number };
type FrameyUiPicture = HTMLDivElement & Required<FrameyUiPictureOptions>;

interface FrameyUiPicturesOptions {
  label?: string;
  items: {
    id?: FrameyUiListId;
    label: string;
    src?: FrameyUiSource;
    render?: FrameyUiRender;
    disabled?: boolean;
  }[];
  value?: FrameyUiListId | null;
  height?: number;
  onselect?: (value: FrameyUiListId) => void;
}

interface FrameyUiPictures extends HTMLDivElement {
  value: FrameyUiListId | null;
  items: FrameyUiPicturesOptions["items"];
}

/** Give it `text` or `render`. */
type FrameyUiScrollOptions = {
  label?: string;
  height?: number;
  text?: string;
  render?: FrameyUiRender;
};

interface FrameyUiHint {
  button?: "x" | "y" | "view" | "menu" | "a" | "b" | "lb" | "rb";
  /** The key that does the same, such as "Delete". */
  key?: string;
  label: string;
  onpress?: () => void;
}
