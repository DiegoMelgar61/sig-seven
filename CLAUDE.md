# CLAUDE.md — SIG-SEVEN

Punto de entrada para Claude. Las obligaciones son las mismas que en `AGENTS.md`, y las reglas viven solo en `docs/ENGINEERING_RULES.md`. Ambos se importan a continuación; no mantener aquí un catálogo propio.

@AGENTS.md

@docs/ENGINEERING_RULES.md

## Notas específicas de Claude

- Si el contenido importado no aparece en el contexto, leer `docs/ENGINEERING_RULES.md` con la herramienta de lectura antes de trabajar.
- Después de una compactación de contexto, volver a leer `docs/ENGINEERING_RULES.md` si no es posible confirmar que sus reglas siguen en contexto.
- Antes de crear o mover módulos, leer `docs/ARCHITECTURE_STANDARD.md` (R17); no se importa aquí para no cargarlo en cada tarea.
- Los subagentes no heredan necesariamente este archivo: su instrucción debe ordenar leer `docs/ENGINEERING_RULES.md` (R01).
