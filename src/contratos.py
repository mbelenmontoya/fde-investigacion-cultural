"""Contrato de datos de la investigacion cultural: que entra al motor y que sale.

Historia de usuario (PE1):
    Como operadora de contenido, quiero que el asistente investigue el contexto
    cultural del periodo para cada marca y me devuelva un resumen estructurado con
    efemerides, conversaciones a aprovechar y temas a evitar, para no rehacer esa
    investigacion a mano cada mes.
"""

from datetime import date
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator


class Entrada(BaseModel):
    """Lo que la operadora le pide al motor: una marca, un periodo y una zona."""

    # Regla 1 (largo minimo y maximo): el nombre de la marca no puede venir vacio.
    marca: str = Field(
        min_length=2,
        max_length=120,
        description="Nombre de la marca para la que se investiga",
    )
    # El perfil guia que momentos culturales le sirven a ESTA marca.
    perfil_marca: str = Field(
        min_length=10,
        max_length=2000,
        description="Tono, voz y tema de la marca, en pocas lineas",
    )
    zona: str = Field(
        min_length=2,
        max_length=80,
        description="Zona a investigar, por ejemplo 'Cono Sur' o 'Hispanoamerica'",
    )
    # Regla 2 (formato con patron): el pais, si viene, es un codigo ISO de 2 letras.
    pais: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{2}$",
        description="Pais en formato ISO-2, por ejemplo AR. Opcional.",
    )
    periodo_inicio: date = Field(description="Primer dia del periodo a investigar")
    periodo_fin: date = Field(description="Ultimo dia del periodo a investigar")

    # Regla 3 (regla que cruza campos): el periodo tiene que ser coherente.
    @model_validator(mode="after")
    def periodo_coherente(self) -> "Entrada":
        if self.periodo_fin < self.periodo_inicio:
            raise ValueError("periodo_fin no puede ser anterior a periodo_inicio")
        return self


class Alcance(str, Enum):
    """Regla (valores permitidos): el scope de una fecha solo puede ser uno de estos."""

    country = "country"
    zone = "zone"
    global_ = "global"


class Efemeride(BaseModel):
    """Una fecha del periodo: un feriado o una fecha de concientizacion."""

    model_config = ConfigDict(extra="forbid")

    fecha: date = Field(description="Dia exacto, en formato YYYY-MM-DD")
    nombre: str = Field(min_length=2, max_length=160, description="Nombre de la fecha")
    scope: Alcance = Field(description="country, zone o global")
    angulo: str = Field(
        min_length=10,
        max_length=300,
        description="Como podria resonar para la audiencia de esta marca",
    )


class Salida(BaseModel):
    """El resumen de contexto cultural que alimenta la planificacion."""

    # extra="forbid": si el modelo agrega campos que no pedimos, la salida es invalida.
    model_config = ConfigDict(extra="forbid")

    holidays: list[Efemeride] = Field(
        default_factory=list, description="Feriados del periodo"
    )
    awareness_dates: list[Efemeride] = Field(
        default_factory=list, description="Fechas de concientizacion del periodo"
    )
    seasonal_mood: str = Field(
        min_length=20,
        max_length=600,
        description="Estado de animo colectivo esperado en el periodo",
    )
    # Regla (minimo de items): al menos una conversacion para aprovechar.
    conversations_to_lean_into: list[str] = Field(
        min_length=1,
        description="Conversaciones puntuales donde la marca puede resonar",
    )
    conversations_to_avoid: list[str] = Field(
        default_factory=list,
        description="Temas que conviene evitar, con su razon",
    )
    # Regla (rango): la confianza va de 0 a 1.
    confianza: float = Field(
        ge=0, le=1, description="Que tan seguro esta el modelo, de 0 a 1"
    )
    requiere_humano: bool = Field(
        description="True si una persona tiene que revisar antes de usarlo"
    )

    @model_validator(mode="after")
    def reglas(self, info: ValidationInfo) -> "Salida":
        # Regla de negocio: con baja confianza, la revisa una persona.
        if self.confianza < 0.6 and not self.requiere_humano:
            raise ValueError(
                "si la confianza es menor a 0.6, requiere_humano debe ser true"
            )
        # Regla del caso (hallazgo PE1): toda fecha debe caer dentro del periodo pedido.
        # El periodo llega por contexto desde el motor; sin contexto, se omite.
        ctx = info.context or {}
        inicio, fin = ctx.get("periodo_inicio"), ctx.get("periodo_fin")
        if inicio and fin:
            for e in [*self.holidays, *self.awareness_dates]:
                if not (inicio <= e.fecha <= fin):
                    raise ValueError(
                        f"la fecha {e.fecha} de '{e.nombre}' esta fuera del periodo "
                        f"{inicio} a {fin}"
                    )
        return self
