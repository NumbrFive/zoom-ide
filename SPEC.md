# ZoomIDE specification

Living north star for [ZoomIDE](https://zoomide.com). It records intent and shape, and it is meant to be revised as the product learns. Formats, types, and interfaces arrive with the phase that needs them.

## Vision

ZoomIDE is an open-source ([MIT](LICENSE)), zoomable, AI-first IDE. It bridges visual, dataflow-style architecture and modern AI-assisted coding.

A program should read clearly at the altitude you are looking from. Far away, you see what the system does. Midway, you see how the pieces sit in parallel and in series. Up close, you edit the code. Grok stays at every altitude and keeps the picture and the source aligned.

## Prototyping

The first version is a native Linux desktop app written entirely in Python, on **PySide6 / Qt**, so we can iterate quickly and judge the feel of zoom and of AI sync.

Parallel work runs on separate Python worker threads. Python is the only backend language at first. If the workflow proves out, later versions can add other backend languages, a TypeScript and Rust (Tauri) desktop shell, or both.

## Semantic zoom

One canvas, three altitudes. Zoom should feel continuous; these levels name what becomes legible.

### Level 1 — Zoomed out

Top-level parallel loops stack vertically. Each shows a shortened, human-readable description of what it does: the program's concurrent concerns, readable at a glance.

### Level 2 — Mid zoom

Zooming into a loop reveals nested boxes, each with a concise description.

- **Parallel** blocks stack vertically and run alongside one another.
- **Series** steps flow left to right and run in order.

Deeper nesting uses the same reading rules. Vertical means alongside; left to right means in sequence.

### Level 3 — Zoomed in

Zooming into a box reveals the Python for that section and lets you edit it there.

## Inter-loop channels

Loops and boxes share data through named channels. A channel shows up as a color-coded indicator light in the top-right corner of every box that uses it, together with a short description and a type tag, so the canvas stays clear of crossing wires.

| Primitive | Meaning |
| --- | --- |
| **FGV** | Functional global variable. A lossy store of the latest value; a newer write replaces the previous one. |
| **Lossless queue** | A thread-safe FIFO. Every value is kept and delivered in order. |
| **User event** | A broadcast. One publish reaches the current subscribers. |

Names, colors, and lifetimes are chosen when the canvas and the runtime need them.

## Bidirectional sync and the symbol catalog

A box description and the Python inside it are two views of one section. Grok keeps those views and a project-wide **symbol catalog** in agreement. The catalog remembers exposed classes and functions so later work can reuse them.

**Top-down.** Editing a description instructs the AI to update the code in that section, and to catalog the classes and functions it exposes.

**Bottom-up.** A manual edit to the Python is reviewed by the AI, which syncs the symbol catalog and the parent box descriptions to what the code now says.

## Workspace

The window is a set of modular panes. Panes resize, and the view inside a pane can be swapped. The first layout:

- **Grok AI Context chat** — top left.
- **Project view** (file hierarchy) and **Git log** — side by side, bottom left.
- **Zoomable interface** — the full right half.

```
┌─────────────────────┬──────────────────────────┐
│ Grok AI Context     │                          │
│ chat                │                          │
│                     │   Zoomable interface     │
├──────────┬──────────┤                          │
│ Project  │ Git log  │                          │
│ view     │          │                          │
└──────────┴──────────┴──────────────────────────┘
```

Further views use the same slots. Two are already in mind:

- **Token usage** — what the current session is spending.
- **Mirror view** — the Python that matches the current zoom. Zoomed all the way out, that may be `main.py`. Zoomed into a box, the source for that section.

## Phases

Each phase leaves the app runnable. Scope inside a phase can move; the order is the plan.

1. **Shell and canvas.** A PySide6 split-pane window and a basic semantic-zoom canvas: three altitudes, descriptions, and editable Python at the innermost level.
2. **Representation.** A project and code model, a mirror view that follows zoom, and channel indicators for FGVs, queues, and user events.
3. **AI sync.** Grok bidirectional sync between descriptions and code, plus the symbol catalog.
4. **Runtime and beyond.** Execute the program, show live channel activity, and expand from there: more views, more backend languages, and possibly a Tauri shell.

When the code moves past this document, update the document at this same altitude and keep the internals next to the code.
