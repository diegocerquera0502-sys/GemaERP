# Análisis Comparativo de Ciberseguridad: SAP / Siesa vs JFStore

Este documento es una evaluación técnica y legal de la postura de ciberseguridad de **JFStore**, contrastada directamente contra los estándares de la industria dictados por ERPs de clase mundial como **SAP** y **Siesa Enterprise**.

Dada la implicación legal de la protección de datos (especialmente si manejas datos de clientes regidos por leyes como la Ley 1581 de Protección de Datos en Colombia o GDPR), este análisis no omite vulnerabilidades.

## 1. Autenticación y Control de Acceso (IAM)

| Característica (SAP / Siesa) | Estado en JFStore | ¿Qué nos falta legal y técnicamente? |
| :--- | :---: | :--- |
| **Cifrado de contraseñas** | 🟢 CUMPLE | Usamos `bcrypt`, el mismo estándar criptográfico de grado militar. |
| **Tokens de Sesión (JWT)** | 🟢 CUMPLE | Usamos JWT para autenticación sin estado. |
| **Roles y Permisos (RBAC)** | 🟢 CUMPLE | Implementado (Admin, Asesor, Auditor, Operario). |
| **Políticas de contraseñas** | 🔴 NO CUMPLE | Forzar caducidad cada 90 días, exigir mayúsculas/números. |
| **Doble Factor (2FA/MFA)** | 🔴 NO CUMPLE | No existe validación por SMS o App Authenticator al iniciar sesión. |
| **Bloqueo por fuerza bruta** | 🔴 NO CUMPLE | Un atacante puede intentar infinitas contraseñas sin que el sistema bloquee al usuario. |

## 2. Cifrado de Datos (En Tránsito y Reposo)

| Característica (SAP / Siesa) | Estado en JFStore | ¿Qué nos falta legal y técnicamente? |
| :--- | :---: | :--- |
| **Cifrado en Tránsito (HTTPS/SSL)** | 🟡 PARCIAL | Operamos en `localhost` (seguro por defecto), pero si lo subes a la nube, los datos viajarían desnudos (HTTP). Falta certificado SSL. |
| **Cifrado en Reposo (TDE)** | 🔴 NO CUMPLE | El archivo `apishoes.db` es un SQLite plano. Si alguien copia el archivo en una memoria USB, puede leer todos los datos financieros. **Solución:** Implementar `SQLCipher` para cifrar el archivo con AES-256. |
| **Gestión de Llaves Maestras** | 🔴 NO CUMPLE | La llave `SECRET_KEY` de los tokens JWT está escrita en el código (`main.py`). Debe extraerse a un archivo invisible `.env` inyectado por el sistema operativo (Vault). |

## 3. Auditoría y Trazabilidad Forense

Para efectos legales, si hay un desfalco, la auditoría debe ser evidencia admisible.

| Característica (SAP / Siesa) | Estado en JFStore | ¿Qué nos falta legal y técnicamente? |
| :--- | :---: | :--- |
| **Registro de Escritura (Crear/Editar)** | 🟢 CUMPLE | Registramos el `id_usuario` en inventarios, cajas y compras. |
| **Registro de Lectura (Quién vio qué)**| 🔴 NO CUMPLE | SAP registra si un usuario exportó o "vio" el reporte financiero. JFStore no registra los eventos de lectura o exportación de Excel. |
| **Logs Inalterables (WORM)** | 🔴 NO CUMPLE | Un administrador de base de datos puede alterar la tabla `cajas_movimientos` para borrar evidencia sin dejar rastro. Falta un sistema de logs externo tipo SIEM (append-only). |

## 4. Seguridad de Red e Infraestructura

| Característica (SAP / Siesa) | Estado en JFStore | ¿Qué nos falta legal y técnicamente? |
| :--- | :---: | :--- |
| **Aislamiento de Red** | 🟢 CUMPLE | Al estar hosteado en `127.0.0.1` (Local), el servidor no tiene puerto abierto al mundo. Esto lo blinda 100% de hackers en internet. |
| **Escudo Proxy / WAF / Firewall** | 🔴 NO CUMPLE | Si JFStore se hace público en la web, FastAPI está expuesto directamente. Carece de un servidor proxy reverso (como NGINX o Cloudflare) para detener ataques de denegación de servicio (DDoS). |

## 5. Continuidad de Negocio y Respaldo (BCP/DR)

| Característica (SAP / Siesa) | Estado en JFStore | ¿Qué nos falta legal y técnicamente? |
| :--- | :---: | :--- |
| **Backups Automáticos** | 🟡 PARCIAL | Tienes el archivo `Generar_Backup.bat`, pero depende de la acción humana o de un cronjob local. |
| **Redundancia Geográfica** | 🔴 NO CUMPLE | Si se quema el disco duro de la computadora local, o entra un virus Ransomware, se pierde la empresa. Falta enviar copias cifradas automáticas a la nube (AWS S3, Google Drive, etc.). |
| **Cifrado de Backups** | 🔴 NO CUMPLE | Los `.zip` generados por tu script no tienen contraseña. |

## 6. Privacidad y Legalidad (Habeas Data / GDPR)

| Característica (SAP / Siesa) | Estado en JFStore | ¿Qué nos falta legal y técnicamente? |
| :--- | :---: | :--- |
| **Consentimiento de Datos** | 🔴 NO CUMPLE | El módulo de "Registro de Clientes" no tiene una casilla de verificación de *"Acepto las políticas de tratamiento de datos"*. Esto es un riesgo legal por multas de la SIC (Superintendencia de Industria y Comercio) u homólogos. |
| **Derecho al Olvido (Anonimización)**| 🔴 NO CUMPLE | Si un cliente exige por ley que borres sus datos, borrarlo dañaría las facturas (POS) ligadas a él. Falta una función de "Anonimización Legal" (convertir su nombre en "Cliente Eliminado"). |

---

> [!CAUTION]
> **Veredicto de Riesgo Legal:**
> Actualmente, JFStore es sumamente seguro contra amenazas *externas* debido a que está aislado en una red local (`localhost`). Sin embargo, su talón de Aquiles son las **amenazas internas** y de **cumplimiento normativo**. 

### Plan de Acción Inmediato (Top 3 Prioridades)
Para acercar tu proyecto a estándares corporativos y protegerte legalmente, recomiendo que me autorices a implementar lo siguiente:

1. **Blindaje de Secretos:** Mover inmediatamente las credenciales y el `SECRET_KEY` a un archivo `.env` para que dejen de existir en el código fuente.
2. **Derecho Legal de Privacidad:** Agregar a la base de datos el campo de `tratamiento_datos` en clientes y la función de anonimización legal para no romper contabilidad.
3. **Contraseñas Seguras y Anti-Fuerza Bruta:** Implementar bloqueo tras 5 intentos fallidos de inicio de sesión y cifrar con contraseña el script de Backup.
