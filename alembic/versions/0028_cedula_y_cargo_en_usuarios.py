"""Versión 5.11 · cédula y cargo (Consejo / Revisor fiscal) en los usuarios.

Solo AGREGA dos columnas a `usuarios` (ambas vacías por defecto, así que ningún usuario existente cambia):
- `documento`  cédula de la persona, normalizada (solo letras y números, en mayúscula). Con ella el sistema cruza a quien recibe un poder.
- `cargo_ph`   «Consejero» o «Revisor fiscal» (vacío = ninguno). Quien lo tiene no puede recibir poderes de otros propietarios.
Más un índice sobre `documento`. Es segura de correr varias veces: agrega solo lo que falte.
La tabla ya existe, así que conserva su Row Level Security en Supabase.

Revision ID: 0028
Revises: 0027
"""
import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

INDICE = "ix_usuarios_documento"


def _columnas(tabla: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(tabla)}


def upgrade() -> None:
    if "documento" not in _columnas("usuarios"):
        op.add_column("usuarios", sa.Column("documento", sa.String(30), nullable=True))
    if "cargo_ph" not in _columnas("usuarios"):
        op.add_column("usuarios", sa.Column("cargo_ph", sa.String(20), nullable=True))
    if INDICE not in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("usuarios")}:
        op.create_index(INDICE, "usuarios", ["documento"])


def downgrade() -> None:
    if INDICE in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("usuarios")}:
        op.drop_index(INDICE, table_name="usuarios")
    with op.batch_alter_table("usuarios") as t:
        for c in ("cargo_ph", "documento"):
            t.drop_column(c)
