// Entry point of the phone page (mobile.html): the desktop's token contract,
// themes and global styles, then the phone overrides, the phone's
// own saved look, the login key out of the URL, then the phone app.
import "../styles/tokens.css";
import "../styles/themes";
import "../styles/base.css";
import "../styles/motion.css";
import "./mobile.css";
import { createRoot } from "react-dom/client";
import { applySavedLook } from "../look";
import { takeHashLink } from "../state";
import { pairFromLink } from "./signin";
import { MobileApp } from "./shell";

void applySavedLook();
// Take the one-shot key (and the tab to open on) and drop the fragment before anything renders.
const link = takeHashLink();

const root = document.getElementById("root");
if (!root) throw new Error("mobile.html has no #root");
// No StrictMode: its doubled effects would spend the one-shot login key twice.
// A `#pair=` link pairs this browser first; the signed-out page then signs in with its device token.
void pairFromLink(link.pair).then((pairError) => {
  createRoot(root).render(<MobileApp link={link} pairError={pairError} />);
});
