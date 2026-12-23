/* Hawkes Market Detective research terminal: mounts into #hmd-app, standalone (web/index.html) or embedded in a page. */
import * as React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app";
import { setRoot } from "./charts";

const host = document.getElementById("hmd-app");
if (host && !host.dataset.hmdMounted) {
  host.dataset.hmdMounted = "1";
  host.classList.add("hmd");
  setRoot(host);
  host.replaceChildren();
  createRoot(host).render(<App host={host} />);
}
