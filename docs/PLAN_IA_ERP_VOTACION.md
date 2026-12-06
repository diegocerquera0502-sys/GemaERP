# Plan Maestro de Implementación de IA en GemaERP (Benchmark por Votación)

> Documento de referencia guardado en el repositorio para Diego y su hermano, replicable en **GemaERP**, **APIShoes**, **PymeControl** y demás proyectos.

---

## 1. Benchmarking por Votación de 9 ERPs del Mercado

Se analizaron **9 plataformas empresariales y ERPs** reales (**SAP Joule**, **Microsoft Dynamics 365 Copilot**, **Oracle NetSuite Ask Oracle**, **Odoo AI**, **Acumatica AI**, **Zoho Zia**, **Shopify Sidekick**, **Alegra Bot** y **Siigo Agente IA**) para votar qué metodologías usan realmente en producción:

| Posición | Metodología / Modelo de IA | Votos | % Consenso | Qué hace |
| :---: | :--- | :---: | :---: | :--- |
| **#1** | **Copiloto Conversacional + Text-to-SQL Seguro** | **9 / 9** | **100%** | Chat integrado en el ERP que traduce preguntas en español a consultas SQL de **solo lectura** (`SELECT`) con control de roles (RBAC). |
| **#2** | **Function Calling + Aprobación Humana (HITL)** | **8 / 9** | **89%** | La IA prepara borradores (órdenes de compra, traslados, cotizaciones) usando funciones oficiales y espera el clic humano de aprobación + auditoría. |
| **#3** | **OCR Multimodal de Facturas y Recibos** | **6 / 9** | **67%** | Extrae datos de fotos/PDF de facturas de proveedor para pre-llenar entradas de almacén y gastos sin digitación manual. |
| **#3** | **RAG (Base de Conocimiento Propia)** | **6 / 9** | **67%** | Responde usando manuales internos, políticas del negocio y normativas fiscales/DIAN propias. |
| **#4** | **Detección Continua de Anomalías y Auditoría** | **5 / 9** | **56%** | Vigila cierres de caja, ajustes de Kardex, ventas bajo costo y facturas duplicadas con alertas tempranas. |
| **#4** | **Predicción de Demanda y Reabastecimiento** | **5 / 9** | **56%** | Cruza ritmo de ventas + `existencias` + `punto_reorden` + `lead_time_dias` para sugerir compras antes de quiebres de stock. |
| **#5** | **Protocolo MCP / Conector Externo (BYO-AI)** | **4 / 9** | **44%** | Exponer herramientas seguras vía Model Context Protocol para conectar con asistentes externos como Gemini o Claude. |

---

## 2. Roadmap de Implementación (5 Fases)

1. **Fase 1 (En progreso — Ganador #1):** Copiloto Conversacional + Text-to-SQL de Solo Lectura (`apps/ia/copilot_logic.py` + endpoints `/ia/*` + Panel Copiloto en `frontend/`).
2. **Fase 2 (Ganador #2):** Function Calling con borradores y aprobación humana (`Ordenes de Compra`, `Traslados`, `Cotizaciones`) + registro en tabla `auditoria`.
3. **Fase 3 (Ganador #3):** Lector OCR de Facturas de Proveedor para `/compras/entradas` + RAG de reglas del negocio y DIAN.
4. **Fase 4 (Ganador #4):** Auditor IA de Caja, Kardex y Anomalías + Motor predictivo de reabastecimiento por talla/color/bodega.
5. **Fase 5 (Ganador #5):** Servidor/Conector MCP reutilizable para GemaERP, APIShoes y PymeControl.

---

## 3. Reglas de Seguridad Obligatorias en Todas las Fases

- **Solo lectura en Text-to-SQL:** Conexión SQLite en modo `?mode=ro` + validador estricto (`SELECT` / `WITH` únicamente; prohibidos `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `PRAGMA`, sentencias múltiples `;`).
- **RBAC por Rol (`usuarios.rol`):** Tablas sensibles (`usuarios` siempre bloqueada; `empleados`, `nominas`, `nominas_detalle`, `auditoria`, `configuracion`, `comprobantes` restringidas a `ADMIN` y `AUDITOR`).
- **Secretos fuera de Git:** Las llaves de API (`GEMINI_API_KEY` o `database/ia_config.json`) deben permanecer en `.gitignore` y nunca subirse a GitHub.
- **Replicación a otros proyectos:** Copiar la carpeta `apps/ia/` y el skill `.agents/skills/erp-ai-copilot/`, adaptando únicamente la descripción del esquema SQL de cada base de datos (`APIShoes`, `PymeControl`, etc.).
