// The trading desk's page (ds5 1): every book's money, state and positions, with Pause and
// Pause all. `poll`: the frame re-reads the provider every 10 s (the provider caches the
// daemon's /books for 30 s so the poll never spends Alpaca's rate limit).
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { BooksView } from "./BooksView";
import { parseTradingView } from "./parse";
import { TradingAdvanced } from "./TradingAdvanced";
import { tradingTabWords } from "./tradingWords";

export default {
  tool: "trading-desk",
  name: "Trading desk",
  title: "Books",
  tabWords: (data) => {
    const view = parseTradingView(data);
    return view ? tradingTabWords(view) : "";
  },
  View: BooksView,
  Advanced: TradingAdvanced,
  empty: {
    label: "No books",
    line: "Add a [[books]] entry to tools/trading-desk/config.toml and restart the daemon.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
