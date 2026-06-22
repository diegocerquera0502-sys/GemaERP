"""
JFSTORE - TEST DE CREACION DE USUARIOS
Valida: crear ADMIN, OPERADOR, AUDITOR, detectar duplicados, inactivar, reactivar
"""
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
OK, FAIL, INFO = "[OK]", "[FAIL]", "[INFO]"
SEP = "-" * 60


def run():
    print("\n" + "=" * 60)
    print("  JFSTORE - VALIDACION CREACION DE USUARIOS")
    print("=" * 60)

    errores = []

    # Login
    print(f"\n{SEP}\n  LOGIN\n{SEP}")
    r = client.post("/auth/login", json={"username": "ADMIN", "password": "admin123"})
    if r.status_code != 200:
        print(f"  {FAIL} Login fallido: {r.json()}")
        return
    token = r.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    print(f"  {OK} Login OK")

    # Limpiar usuarios de prueba si existen
    import sqlite3
    conn = sqlite3.connect("database/apishoes.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM usuarios WHERE username IN ('TEST_ADMIN','TEST_OPER','TEST_AUDI')")
    conn.commit()
    conn.close()
    print(f"  {INFO} Limpieza de usuarios de prueba OK")

    # PRUEBA 1: Crear usuario ADMIN
    print(f"\n{SEP}\n  PRUEBA 1: Crear usuario TEST_ADMIN\n{SEP}")
    r = client.post("/usuarios", json={
        "username": "TEST_ADMIN",
        "password": "clave1234",
        "nombre": "ADMINISTRADOR DE PRUEBA",
        "rol": "ADMIN"
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code == 200:
        print(f"  {OK} Usuario ADMIN creado correctamente")
    else:
        print(f"  {FAIL} Error al crear ADMIN: {r.json().get('detail', r.text)}")
        errores.append("PRUEBA 1: crear ADMIN")

    # PRUEBA 2: Crear usuario OPERADOR
    print(f"\n{SEP}\n  PRUEBA 2: Crear usuario TEST_OPER\n{SEP}")
    r = client.post("/usuarios", json={
        "username": "TEST_OPER",
        "password": "clave5678",
        "nombre": "OPERADOR DE PRUEBA",
        "rol": "OPERADOR"
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code == 200:
        print(f"  {OK} Usuario OPERADOR creado correctamente")
    else:
        print(f"  {FAIL} Error al crear OPERADOR: {r.json().get('detail', r.text)}")
        errores.append("PRUEBA 2: crear OPERADOR")

    # PRUEBA 3: Crear usuario AUDITOR
    print(f"\n{SEP}\n  PRUEBA 3: Crear usuario TEST_AUDI\n{SEP}")
    r = client.post("/usuarios", json={
        "username": "TEST_AUDI",
        "password": "auditor99",
        "nombre": "AUDITOR DE PRUEBA",
        "rol": "AUDITOR"
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code == 200:
        print(f"  {OK} Usuario AUDITOR creado correctamente")
    else:
        print(f"  {FAIL} Error al crear AUDITOR: {r.json().get('detail', r.text)}")
        errores.append("PRUEBA 3: crear AUDITOR")

    # PRUEBA 4: Duplicado - debe fallar
    print(f"\n{SEP}\n  PRUEBA 4: Intentar duplicar TEST_ADMIN (debe fallar)\n{SEP}")
    r = client.post("/usuarios", json={
        "username": "TEST_ADMIN",
        "password": "otrapassword",
        "nombre": "OTRO ADMIN",
        "rol": "ADMIN"
    }, headers=auth)
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code == 400:
        print(f"  {OK} Duplicado rechazado correctamente: {r.json().get('detail')}")
    else:
        print(f"  {FAIL} El duplicado NO fue rechazado (status: {r.status_code})")
        errores.append("PRUEBA 4: duplicado debe rechazarse")

    # PRUEBA 5: Login con el nuevo usuario
    print(f"\n{SEP}\n  PRUEBA 5: Login con TEST_OPER\n{SEP}")
    r = client.post("/auth/login", json={"username": "TEST_OPER", "password": "clave5678"})
    print(f"  {INFO} Status: {r.status_code} | {r.json()}")
    if r.status_code == 200:
        print(f"  {OK} Login con nuevo usuario OK. Rol: {r.json()['user']['rol']}")
    else:
        print(f"  {FAIL} No se pudo hacer login con el nuevo usuario")
        errores.append("PRUEBA 5: login con nuevo usuario")

    # PRUEBA 6: Obtener lista de usuarios
    print(f"\n{SEP}\n  PRUEBA 6: Listar usuarios\n{SEP}")
    r = client.get("/usuarios", headers=auth)
    print(f"  {INFO} Status: {r.status_code} | Total usuarios: {len(r.json())}")
    if r.status_code == 200:
        for u in r.json():
            estado = "ACTIVO" if u['activo'] else "INACTIVO"
            print(f"    - [{u['id']}] {u['username']:<20} ROL: {u['rol']:<10} {estado}")
        print(f"  {OK} Lista de usuarios OK")
    else:
        errores.append("PRUEBA 6: listar usuarios")

    # PRUEBA 7: Inactivar TEST_AUDI
    print(f"\n{SEP}\n  PRUEBA 7: Inactivar TEST_AUDI\n{SEP}")
    # Obtener ID de TEST_AUDI
    r_users = client.get("/usuarios", headers=auth)
    audi_id = next((u["id"] for u in r_users.json() if u["username"] == "TEST_AUDI"), None)
    if audi_id:
        r = client.delete(f"/usuarios/{audi_id}", headers=auth)
        print(f"  {INFO} Status: {r.status_code} | {r.json()}")
        if r.status_code == 200:
            print(f"  {OK} Usuario TEST_AUDI inactivado (ID: {audi_id})")
        else:
            print(f"  {FAIL} No se pudo inactivar")
            errores.append("PRUEBA 7: inactivar usuario")
    else:
        print(f"  {FAIL} No se encontro el ID de TEST_AUDI")
        errores.append("PRUEBA 7: encontrar TEST_AUDI")

    # RESUMEN
    print("\n" + "=" * 60)
    print("  RESUMEN FINAL")
    print("=" * 60)
    pruebas = [
        "Crear usuario ADMIN",
        "Crear usuario OPERADOR",
        "Crear usuario AUDITOR",
        "Rechazar usuario duplicado",
        "Login con nuevo usuario",
        "Listar todos los usuarios",
        "Inactivar usuario",
    ]
    for i, p in enumerate(pruebas, 1):
        tag = f"PRUEBA {i}"
        resultado = f"{FAIL} FALLO" if any(tag in e for e in errores) else f"{OK} OK"
        print(f"  {p:<40} {resultado}")

    print("")
    if not errores:
        print("  [OK] TODAS LAS PRUEBAS DE USUARIOS PASARON!")
    else:
        print(f"  [FAIL] Errores: {', '.join(errores)}")
    print("=" * 60)


if __name__ == "__main__":
    run()
