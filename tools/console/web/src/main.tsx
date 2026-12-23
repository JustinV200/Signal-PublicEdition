// Entry point: the token contract, the themes and global styles, the saved
// look (read before the first render when the tab already has a session), the
// login key out of the URL, then the app.
import "./styles/tokens.css";
import "./styles/themes";
import "./styles/base.css";
import "./styles/motion.css";
import { createRoot } from "react-dom/client";
import { App } from "./app";
import { applySavedLook } from "./look";
import { takeHashLink } from "./state";

void applySavedLook();
// Take the one-shot key (and the view to open on) and drop the fragment before anything renders.
const link = takeHashLink();

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root");
// No StrictMode: its doubled effects would spend the one-shot login key twice.
createRoot(root).render(<App link={link} />);
