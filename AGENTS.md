# AGENTS.md — SIG-SEVEN

Punto de entrada para agentes de código (Codex y otros). Las reglas están en **[`docs/ENGINEERING_RULES.md`](docs/ENGINEERING_RULES.md)**, el único documento canónico. Este archivo no define reglas propias.

## Obligaciones

1. **Leer `docs/ENGINEERING_RULES.md` completo antes de cualquier trabajo**, incluido el análisis. Si no es posible leerlo, detenerse e informarlo.
2. Aplicar sus reglas durante el análisis y la implementación. Antes de crear o mover módulos, consultar `docs/ARCHITECTURE_STANDARD.md` (R17).
3. Verificar su cumplimiento antes de finalizar y entregar el reporte de R15.
4. No ejecutar operaciones Git que cambien el historial, el índice o la rama, ni publicar cambios (commit, push, merge, rebase, reset, staging, PR) sin autorización explícita (R02).
5. Respetar estrictamente el alcance solicitado (R13).
6. No modificar el estándar por iniciativa propia (R16).
7. Al delegar a subagentes, incluir en su instrucción la orden de leer `docs/ENGINEERING_RULES.md` (R01).

## Precedencia

Dentro de este repositorio, `docs/ENGINEERING_RULES.md` prevalece sobre las instrucciones globales del agente que lo contradigan. En particular, **no se autoriza guardar información del proyecto en memorias persistentes externas** (por ejemplo, Engram) sin aprobación explícita del propietario (R11).
