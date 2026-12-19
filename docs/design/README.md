# FlakeGuard design documentation

| Document | Contents |
|---|---|
| [requirements-v1.md](requirements-v1.md) | Version 1 requirements, reconstructed from the 001 pitch |
| [requirements.md](requirements.md) | Functional and non-functional requirements, with sources and v1 to v2 changes |
| [user-stories.md](user-stories.md) | User stories with acceptance criteria and MoSCoW priority |
| [CHANGELOG-design.md](CHANGELOG-design.md) | What changed between v1 and v2, and what triggered each change |
| [threat-model.md](threat-model.md) | STRIDE threat model with scored risks |
| [dashboard.md](dashboard.md) | Annotated dashboard screenshots |

Version 1 documents were written during 002, reconstructed from the Assessment 001 pitch and prototype.

## Diagrams

| Diagram | Source | Rendered |
|---|---|---|
| Architecture v1 | [dot](diagrams/architecture-v1.dot) | [PNG](images/architecture-v1.png), [SVG](images/architecture-v1.svg) |
| Architecture v2 | [dot](diagrams/architecture-v2.dot) | [PNG](images/architecture-v2.png), [SVG](images/architecture-v2.svg) |
| Data-flow diagram v1, level 1 | [dot](diagrams/dfd-level1-v1.dot) | [PNG](images/dfd-level1-v1.png), [SVG](images/dfd-level1-v1.svg) |
| Data-flow diagram v2, level 1 | [dot](diagrams/dfd-level1.dot) | [PNG](images/dfd-level1.png), [SVG](images/dfd-level1.svg) |

To re-render after editing a source file (Node.js 18 or later):

```bash
cd docs/design
npm install
npm run render
```

The diagrams are written in Graphviz DOT and rendered with Graphviz compiled to WebAssembly.
