import sqlite3
import os
import re
from urllib.parse import urlparse

class CursorWrapper:
    def __init__(self, raw_cursor, is_postgres):
        self._cursor = raw_cursor
        self._is_postgres = is_postgres
        self._lastrowid = None

    def execute(self, query, params=None):
        if self._is_postgres:
            query = query.replace('?', '%s')
            is_insert = query.strip().upper().startswith("INSERT")
            
            table_name = None
            if is_insert:
                match = re.search(r'insert\s+(?:or\s+\w+\s+)?into\s+(\w+)', query, re.IGNORECASE)
                if match:
                    table_name = match.group(1).lower()
            
            should_append_returning = (
                is_insert 
                and "RETURNING" not in query.upper()
                and table_name not in ('existencias', 'clientes_creditos', 'cuentas_puc')
            )
            
            if should_append_returning:
                query += " RETURNING id"
                
            if params is None:
                self._cursor.execute(query)
            else:
                self._cursor.execute(query, params)
                
            if should_append_returning:
                try:
                    row = self._cursor.fetchone()
                    if row:
                        if isinstance(row, dict):
                            self._lastrowid = list(row.values())[0]
                        elif hasattr(row, 'keys'): # RealDictRow or DictRow
                            self._lastrowid = row[0]
                        else:
                            self._lastrowid = row[0]
                except Exception as e:
                    print(f"Error fetching RETURNING id in Postgres cursor wrapper: {e}")
                    self._lastrowid = None
        else:
            if params is None:
                self._cursor.execute(query)
            else:
                self._cursor.execute(query, params)
            self._lastrowid = self._cursor.lastrowid
        return self

    def executemany(self, query, seq_of_parameters):
        if self._is_postgres:
            query = query.replace('?', '%s')
        self._cursor.executemany(query, seq_of_parameters)
        return self

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    def fetchmany(self, size=None):
        if size is None:
            return self._cursor.fetchmany()
        return self._cursor.fetchmany(size)

    @property
    def lastrowid(self):
        return self._lastrowid

    def __getattr__(self, name):
        return getattr(self._cursor, name)

    def __setattr__(self, name, value):
        if name in ('_cursor', '_is_postgres', '_lastrowid'):
            self.__dict__[name] = value
        else:
            setattr(self._cursor, name, value)


class ConnectionWrapper:
    def __init__(self, raw_conn, is_postgres):
        self._conn = raw_conn
        self._is_postgres = is_postgres

    def cursor(self, *args, **kwargs):
        if self._is_postgres:
            from psycopg2.extras import DictCursor
            if 'cursor_factory' not in kwargs:
                kwargs['cursor_factory'] = DictCursor
        raw_cursor = self._conn.cursor(*args, **kwargs)
        return CursorWrapper(raw_cursor, self._is_postgres)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.rollback()
        else:
            self.commit()
        self.close()

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __setattr__(self, name, value):
        if name in ('_conn', '_is_postgres'):
            self.__dict__[name] = value
        else:
            setattr(self._conn, name, value)


class DatabaseManager:
    def __init__(self, db_path="database/pyme_control.db"):
        self.db_path = db_path
        self.db_url = os.environ.get("DATABASE_URL")
        self.is_postgres = self.db_url is not None
        
        if not self.is_postgres:
            db_dir = os.path.dirname(self.db_path)
            if db_dir:
                os.makedirs(db_dir, exist_ok=True)
        self.conn = None

    def connect(self):
        if self.is_postgres:
            import psycopg2
            from psycopg2.extras import DictCursor
            
            # Parsear la URL de conexión
            result = urlparse(self.db_url)
            username = result.username
            password = result.password
            database = result.path[1:]
            hostname = result.hostname
            port = result.port
            
            self.conn = psycopg2.connect(
                database=database,
                user=username,
                password=password,
                host=hostname,
                port=port
            )
            return ConnectionWrapper(self.conn, self.is_postgres)
        else:
            self.conn = sqlite3.connect(self.db_path, timeout=30.0)
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.conn.execute("PRAGMA journal_mode = WAL")
            return ConnectionWrapper(self.conn, self.is_postgres)

    def initialize_schema(self, schema_path="database/schema_v1.sql"):
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_sql = f.read()
        
        conn = self.connect()
        cursor = conn.cursor()
        
        try:
            if self.is_postgres:
                # Separar sentencias por punto y coma y ejecutarlas individualmente para emular executescript
                # y controlar errores dialectales de SQLite -> Postgres
                statements = schema_sql.split(";")
                for stmt in statements:
                    stmt = stmt.strip()
                    if not stmt:
                        continue
                    
                    # Traducción dialectal rápida de SQLite a PostgreSQL
                    stmt = stmt.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
                    stmt = stmt.replace("AUTOINCREMENT", "")
                    stmt = stmt.replace("DATETIME DEFAULT CURRENT_TIMESTAMP", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
                    stmt = stmt.replace("CHECK(tipo_movimiento IN ('ENTRADA', 'SALIDA', 'AJUSTE', 'TRASLADO'))", "")
                    
                    # Convertir INSERT OR IGNORE a INSERT con ON CONFLICT para Postgres
                    if "INSERT OR IGNORE INTO" in stmt:
                        stmt = stmt.replace("INSERT OR IGNORE INTO", "INSERT INTO")
                        if "categorias" in stmt:
                            stmt += " ON CONFLICT (id) DO NOTHING"
                        elif "unidades_medida" in stmt:
                            stmt += " ON CONFLICT (id) DO NOTHING"
                        elif "bodegas" in stmt:
                            stmt += " ON CONFLICT (id) DO NOTHING"
                        elif "usuarios" in stmt:
                            stmt += " ON CONFLICT (id) DO NOTHING"
                        elif "cuentas_puc" in stmt:
                            stmt += " ON CONFLICT (codigo) DO NOTHING"
                        elif "clientes" in stmt:
                            stmt += " ON CONFLICT (nit) DO NOTHING"
                        elif "resoluciones_facturacion" in stmt:
                            stmt += " ON CONFLICT (id) DO NOTHING"
                    
                    try:
                        cursor.execute(stmt)
                        conn.commit()
                    except Exception as stmt_err:
                        conn.rollback()
                        err_str = str(stmt_err).lower()
                        # Ignorar errores inofensivos de tablas que ya existen o llaves duplicadas de semillas
                        if "already exists" in err_str or "duplicate key" in err_str:
                            continue
                        else:
                            print(f"Advertencia ejecutando sentencia de esquema en Postgres: {stmt_err}")
                
                # Migración de columnas de contingencia para Postgres
                try:
                    cursor.execute("ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen TEXT DEFAULT '/uploads/default_shoe.png'")
                    conn.commit()
                except Exception as pg_col_err:
                    conn.rollback()
                    print(f"Advertencia agregando columna imagen en Postgres: {pg_col_err}")

                print("Esquema de base de datos PostgreSQL inicializado/sincronizado.")
            else:
                # SQLite estándar
                conn.executescript(schema_sql)
                conn.commit()
                
                # Migración de columnas de contingencia para SQLite
                cursor = conn.cursor()
                cursor.execute("PRAGMA table_info(productos)")
                existing_columns = [column[1] for column in cursor.fetchall()]
                required_columns_prod = [
                    ('porcentaje_iva', "DECIMAL(5, 2) DEFAULT 0.00"),
                    ('id_usuario_crea', "INTEGER"),
                    ('id_usuario_modif', "INTEGER"),
                    ('fecha_modificacion', "TIMESTAMP"),
                    ('codigo_barras_ean', "TEXT"),
                    ('codigo_unspsc', "TEXT"),
                    ('unidad_medida_dian', "TEXT DEFAULT '94'"),
                    ('tipo_item', "TEXT DEFAULT 'PRODUCTO'"),
                    ('porcentaje_inc', "DECIMAL(5, 2) DEFAULT 0.00"),
                    ('es_perecedero', "BOOLEAN DEFAULT 0"),
                    ('imagen', "TEXT DEFAULT '/uploads/default_shoe.png'")
                ]
                for col_name, col_def in required_columns_prod:
                    if col_name not in existing_columns:
                        conn.execute(f"ALTER TABLE productos ADD COLUMN {col_name} {col_def}")
                
                # Sincronización de proveedores
                cursor.execute("PRAGMA table_info(proveedores)")
                existing_columns_prov = [column[1] for column in cursor.fetchall()]
                required_columns_prov = [
                    ('regimen_fiscal', "TEXT DEFAULT 'NO RESPONSABLE'"),
                    ('porcentaje_retefuente', "DECIMAL(5, 2) DEFAULT 0.00"),
                    ('id_usuario_crea', "INTEGER"),
                    ('id_usuario_modif', "INTEGER"),
                    ('fecha_modificacion', "TIMESTAMP"),
                    ('tipo_documento', "TEXT DEFAULT 'NIT'"),
                    ('digito_verificacion', "TEXT"),
                    ('porcentaje_reteiva', "DECIMAL(5, 2) DEFAULT 0.00"),
                    ('porcentaje_reteica', "DECIMAL(5, 2) DEFAULT 0.00"),
                    ('responsabilidades_fiscales', "TEXT DEFAULT 'R-99-PN'"),
                    ('codigo_ciiu', "TEXT"),
                    ('tipo_persona', "TEXT DEFAULT 'JURIDICA'"),
                    ('departamento', "TEXT DEFAULT 'BOGOTA D.C.'"),
                    ('banco_nombre', "TEXT"),
                    ('banco_tipo_cuenta', "TEXT DEFAULT 'AHORROS'"),
                    ('banco_numero_cuenta', "TEXT")
                ]
                for col_name, col_def in required_columns_prov:
                    if col_name not in existing_columns_prov:
                        conn.execute(f"ALTER TABLE proveedores ADD COLUMN {col_name} {col_def}")

                conn.commit()
                print("Base de datos SQLite sincronizada correctamente.")
        except Exception as e:
            print(f"Error inicializando esquema: {e}")
        finally:
            conn.close()

    def fetch_all(self, query, params=()):
        conn = self.connect()
        if self.is_postgres:
            from psycopg2.extras import RealDictCursor
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            query = query.replace('?', '%s')
        else:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
        try:
            cursor.execute(query, params)
            rows = cursor.fetchall()
            # Convertir a lista de diccionarios estándar
            return [dict(r) for r in rows]
        except Exception as e:
            print(f"Error en fetch_all: {e}")
            return []
        finally:
            conn.close()

    def fetch_one(self, query, params=()):
        conn = self.connect()
        if self.is_postgres:
            from psycopg2.extras import RealDictCursor
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            query = query.replace('?', '%s')
        else:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
        try:
            cursor.execute(query, params)
            row = cursor.fetchone()
            return dict(row) if row else None
        except Exception as e:
            print(f"Error en fetch_one: {e}")
            return None
        finally:
            conn.close()

    def execute_query(self, query, params=()):
        conn = self.connect()
        if self.is_postgres:
            query = query.replace('?', '%s')
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            conn.commit()
            return cursor
        except Exception as e:
            print(f"Error en execute_query: {e}")
            return None
        finally:
            conn.close()

    def execute_transaction(self, operations):
        conn = self.connect()
        cursor = conn.cursor()
        try:
            for query, params in operations:
                if self.is_postgres:
                    query = query.replace('?', '%s')
                cursor.execute(query, params)
            conn.commit()
            return True, "Operación exitosa"
        except Exception as e:
            conn.rollback()
            error_msg = str(e)
            print(f"Error en transacción: {error_msg}")
            return False, error_msg
        finally:
            conn.close()
