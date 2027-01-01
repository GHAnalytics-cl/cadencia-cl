"""Referencias portables para los informes de evaluación."""

from pathlib import Path


def ruta_publicable(ruta: Path, raiz: Path) -> str:
    """Conserva la ruta dentro del proyecto y omite directorios privados externos."""
    absoluta = ruta.resolve()
    try:
        return absoluta.relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return f"externo/{absoluta.name}"


def modelo_publicable(valor: str | None, raiz: Path) -> str | None:
    """Mantiene identificadores de catálogo y acorta rutas locales explícitas."""
    if valor and (Path(valor).is_absolute() or valor.startswith(("./", "../", "~/"))):
        return ruta_publicable(Path(valor).expanduser(), raiz)
    return valor
