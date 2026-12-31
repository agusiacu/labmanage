-- Las columnas "clave" guardan el nombre normalizado (sin mayúsculas ni espacios
-- repetidos) para impedir duplicados como "Primers" y "primers".

CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    clave TEXT NOT NULL UNIQUE,
    contrasena_hash TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('administrador', 'operador')),
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta TEXT,
    version_sesion INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL
);

CREATE TABLE protocolos (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    clave TEXT NOT NULL UNIQUE,
    descripcion TEXT NOT NULL DEFAULT '',
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1))
);

CREATE TABLE protocolo_pasos (
    protocolo_id INTEGER NOT NULL REFERENCES protocolos (id) ON DELETE CASCADE,
    orden INTEGER NOT NULL,
    texto TEXT NOT NULL,
    PRIMARY KEY (protocolo_id, orden)
);

CREATE TABLE protocolo_temperaturas (
    protocolo_id INTEGER NOT NULL REFERENCES protocolos (id) ON DELETE CASCADE,
    orden INTEGER NOT NULL,
    etapa TEXT NOT NULL,
    minima REAL NOT NULL,
    maxima REAL NOT NULL,
    PRIMARY KEY (protocolo_id, orden),
    CHECK (minima <= maxima)
);

CREATE TABLE insumos (
    id INTEGER PRIMARY KEY,
    protocolo_id INTEGER NOT NULL REFERENCES protocolos (id),
    nombre TEXT NOT NULL,
    clave TEXT NOT NULL,
    unidad TEXT NOT NULL,
    cantidad INTEGER NOT NULL DEFAULT 0 CHECK (cantidad >= 0),
    stock_minimo INTEGER NOT NULL DEFAULT 0 CHECK (stock_minimo >= 0),
    vencimiento TEXT,
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    UNIQUE (protocolo_id, clave)
);

-- "variacion" es el efecto sobre el stock. La suma de las variaciones de un insumo
-- siempre coincide con insumos.cantidad. El tipo 'uso_previo' conserva los consumos
-- anteriores a la migración: cuenta para las estadísticas, pero no altera el stock.
CREATE TABLE movimientos (
    id INTEGER PRIMARY KEY,
    insumo_id INTEGER NOT NULL REFERENCES insumos (id),
    usuario_id INTEGER REFERENCES usuarios (id),
    tipo TEXT NOT NULL CHECK (
        tipo IN ('inicial', 'uso_previo', 'ingreso', 'uso', 'ajuste', 'descarte')
    ),
    cantidad INTEGER NOT NULL CHECK (cantidad >= 0),
    variacion INTEGER NOT NULL,
    stock_resultante INTEGER NOT NULL CHECK (stock_resultante >= 0),
    fecha TEXT NOT NULL,
    nota TEXT NOT NULL DEFAULT ''
);

CREATE INDEX movimientos_por_insumo ON movimientos (insumo_id, id);
CREATE INDEX movimientos_por_fecha ON movimientos (fecha);

CREATE TABLE personal (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    clave TEXT NOT NULL UNIQUE,
    telefono TEXT NOT NULL,
    correo TEXT NOT NULL,
    direccion TEXT NOT NULL DEFAULT '',
    obra_social TEXT NOT NULL DEFAULT '',
    estado_civil TEXT NOT NULL DEFAULT '',
    fecha_nacimiento TEXT
);
