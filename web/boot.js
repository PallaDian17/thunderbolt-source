// Starts THUNDERBOLT in the page: loads Python (Pyodide), asks the browser for a GPU, unpacks the
// game and then calls its step() once for every frame the browser is about to show.
"use strict";

const GAME_BUNDLE = "thunderbolt.zip";
const GAME_DIR = "/game";
const PYTHON_PACKAGES = ["numpy", "pygame-ce"];
const KEYS_THE_PAGE_MUST_NOT_SCROLL_ON = new Set(["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " ", "Enter"]);

const FRAME_TIMES_KEPT = 240;          // how many frames of timing window.thunderboltFrameMs holds
const WANTS_2D = new URLSearchParams(location.search).has("2d");
const RETRY_IN_2D = "\n\nReload to try again, or add ?2d to the address to play in the 2D view.";

const statusBox = document.getElementById("status");
const message = document.getElementById("message");
let stopped = false;                   // set by fail(): the frame loop ends and the message stays up

function say(text) {
  statusBox.hidden = false;
  message.textContent = text;
}

function fail(error) {
  console.error(error);
  stopped = true;
  statusBox.classList.add("error");
  say("The game stopped:\n\n" + (error && error.message ? error.message : String(error)));
}

// The GPU device, the canvas it draws to and the canvas format, or null when this browser has no
// WebGPU or will not hand a device over. The game then draws its 2D view.
async function requestGpu(canvas) {
  if (!navigator.gpu) return null;
  try {
    const adapter = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
    if (!adapter) return null;
    const device = await adapter.requestDevice();
    const format = navigator.gpu.getPreferredCanvasFormat();
    const context = canvas.getContext("webgpu");
    context.configure({ device, format, alphaMode: "opaque" });
    // An error the GPU reports later (a rejected shader, memory running out) would otherwise leave a
    // black picture with the game running unseen behind it.
    device.addEventListener("uncapturederror", (event) =>
      fail(new Error("The GPU reported an error: " + event.error.message + RETRY_IN_2D)));
    device.lost.then((info) => fail(new Error("The browser took the GPU away: " + info.message + RETRY_IN_2D)));
    return { device, context, format };
  } catch (error) {
    console.warn("No WebGPU device, using the 2D view:", error);
    return null;
  }
}

async function unpackGame(pyodide) {
  const response = await fetch(GAME_BUNDLE);
  if (!response.ok) throw new Error(`could not fetch ${GAME_BUNDLE}: ${response.status}`);
  pyodide.unpackArchive(await response.arrayBuffer(), "zip", { extractDir: GAME_DIR });
}

// Calls the game once per display frame. How long each call took (ms) is kept in
// window.thunderboltFrameMs, newest last, for anyone measuring.
function run(step) {
  const times = (window.thunderboltFrameMs = []);
  const frame = () => {
    if (stopped) return;
    let more;
    const started = performance.now();
    try {
      more = step();
    } catch (error) {
      fail(error);
      return;
    }
    times.push(performance.now() - started);
    if (times.length > FRAME_TIMES_KEPT) times.shift();
    if (stopped) return;                             // a GPU error arrived while the frame was being drawn
    if (more) requestAnimationFrame(frame);
    else say("Thanks for flying. Reload the page to play again.");
  };
  requestAnimationFrame(frame);
}

async function main() {
  if (typeof loadPyodide !== "function") {
    throw new Error("The Python runtime did not load. Check the network connection and reload the page.");
  }
  say("Starting Python…");
  const pyodide = await loadPyodide();
  window.thunderboltPython = pyodide;               // a handle for debugging from the browser console
  pyodide._api._skip_unwind_fatal_error = true;     // Pyodide's documented switch for SDL programs
  say("Loading pygame and numpy…");
  await pyodide.loadPackage(PYTHON_PACKAGES);
  pyodide.canvas.setCanvas2D(document.getElementById("canvas"));

  const world = document.getElementById("world");
  const gpu = WANTS_2D ? null : await requestGpu(world);
  if (gpu) window.thunderbolt = gpu;
  else world.hidden = true;                          // no WebGPU: the game draws its 2D view on the other canvas
                                                     // (Python hides it too if the renderer cannot be built)

  say("Unpacking the game…");
  await unpackGame(pyodide);
  say("Building the world…");
  const step = pyodide.runPython(
    `import sys\nsys.path.insert(0, "${GAME_DIR}")\nfrom thunderbolt.web_main import boot\nboot()`);
  statusBox.hidden = true;
  run(step);
}

window.addEventListener("keydown", (event) => {
  if (KEYS_THE_PAGE_MUST_NOT_SCROLL_ON.has(event.key)) event.preventDefault();
});
main().catch(fail);
