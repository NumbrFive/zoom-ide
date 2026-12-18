# ZoomIDE specification

## Vision

[ZoomIDE](https://zoomide.com) is an open-source ([MIT](LICENSE)), zoomable, AI-first IDE. It bridges visual, dataflow-style architecture and modern AI-assisted coding.

A user brings an API key for the provider they choose: Grok/xAI, OpenAI, Anthropic, a local or compatible endpoint, or another. Grok is a co-designer and founding collaborator of ZoomIDE, and one of the providers a user may select.

A program should read clearly at any altitude. The chosen assistant keeps the picture and the source aligned.

## Prototyping

The first version is a native Linux desktop app written entirely in Python, on **PySide6 / Qt**, so we can iterate quickly and judge the feel of zoom and of AI sync.

Parallel work runs on separate Python worker threads. Python is the only backend language at first. If the workflow proves out, later versions can add other backend languages, a TypeScript and Rust (Tauri) desktop shell, or both.

## One canvas, unlimited altitudes

There is one canvas, with unlimited altitudes. Blocks are highly decoupled and cohesive. They nest as deep as the system needs. The same layout rule holds at every altitude, including the top:

- **Series** workflows flow horizontally, left to right, with clean fork and join execution arrows.
- **Parallel** processes stack vertically, above and below each other.

Zoomed out, a block shows its title, a shortened human-readable description, and its channel indicator lights.

Zoomed into a composite block, that block's own orchestrating Python sits on the left — the calls it makes — beside the child sub-blocks it calls, on the right. Series children flow left to right. Parallel children stack vertically. The anatomy is fractal: zooming into any child repeats it until a leaf block of pure Python.

**Top level.** Fully zoomed out, the canvas represents `main.py`. In the reference sketch, `Init` runs first and forks into four parallel threads, stacked vertically: `Application Manager`, `Digital Input`, `Analog Input`, and `Database`. `Application Manager` initiates a stop. `Close` runs once all four have exited.

**Inside `Init`.** The left side is the Python that calls the constructors. The right side is those children in series: `DI Ctor`, then `AI Ctor`, then `DB Ctor`. Each of those opens the same way.

## Execution arrows and channels

Execution arrows and channel lights answer different questions, at every altitude.

**Execution arrows** draw series order and the fork/join lifecycle of parallel work.

**Channel lights** show live communication between loops. A shared channel appears as a color-coded indicator in the top-right corner of each connected block, with a short description and a type tag. Arrows stay an execution diagram; channel state stays on the lights.

| Primitive | Meaning |
| --- | --- |
| **FGV** | Functional global variable. A lossy store of the latest value; a newer write replaces the previous one. |
| **Lossless queue** | A thread-safe FIFO. Every value is kept and delivered in order. |
| **User event** | A broadcast. One publish reaches the current subscribers. A stop signal is one example. |

Names, colors, and lifetimes are chosen when the canvas and the runtime need them.

## Bidirectional sync and the symbol catalog

A block's description and the Python inside it are two views of one section. The user's chosen assistant keeps those views and a project-wide **symbol catalog** in agreement. The catalog remembers exposed classes and functions so later work can reuse them.

**Top-down.** Editing a description instructs the assistant to update the code in that section, and to catalog the classes and functions it exposes.

**Bottom-up.** A manual edit to the Python is reviewed by the assistant, which syncs the symbol catalog and the parent block descriptions to what the code now says.

## Workspace

The window is a set of modular panes. Panes resize, and the view inside a pane can be swapped. The first layout:

- **AI Context chat** — top left, powered by the user's chosen provider and API key. Grok is recognized as a founding collaborator and as one provider the user may choose.
- **Project view** (file hierarchy) and **Git log** — side by side, bottom left.
- **Zoomable interface** — the full right half.

```
┌─────────────────────┬──────────────────────────┐
│ AI Context          │                          │
│ chat                │                          │
│                     │   Zoomable interface     │
├──────────┬──────────┤                          │
│ Project  │ Git log  │                          │
│ view     │          │                          │
└──────────┴──────────┴──────────────────────────┘
```

Further views use the same slots. Two are already in mind:

- **Token usage** — what the current session is spending with the chosen provider.
- **Mirror view** — the Python that matches the current zoom. Zoomed all the way out, that is `main.py`. Zoomed into a composite block, that block's orchestrating code. Zoomed into a leaf, its pure Python.

## Phases

Each phase leaves the app runnable. Scope inside a phase can move; the order is the plan.

1. **Shell and canvas.** A PySide6 split-pane window and a basic semantic-zoom canvas: unlimited altitudes, the series/parallel rule, descriptions when zoomed out, and orchestrating Python beside child blocks when zoomed in.
2. **Representation.** A project and code model, a mirror view that follows zoom, execution arrows for series and fork/join, and channel indicators for FGVs, queues, and user events.
3. **AI sync.** Bring-your-own-key access to the user's chosen provider, bidirectional sync between descriptions and code, and the symbol catalog.
4. **Runtime and beyond.** Execute the program, show live channel activity, and expand from there: more views, more backend languages, and possibly a Tauri shell.

When the code moves past this document, update the document at this same altitude and keep the internals next to the code.
