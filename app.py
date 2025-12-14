# app.py (versión corregida y ordenada)
from flask import Flask, render_template, request, redirect, session, flash, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from flask_mail import Mail, Message
from database.db import get_connection
import qrcode
import os
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from datetime import datetime
from calendar import monthrange
from datetime import date

# BLOQUES DE HORARIO
BLOQUES_HORARIO = [
    {"id": 1, "inicio": "08:00", "fin": "09:30"},
    {"id": 2, "inicio": "09:30", "fin": "11:00"},
    {"id": 3, "inicio": "11:00", "fin": "12:30"},
    {"id": 4, "inicio": "12:30", "fin": "14:00"},
    {"id": 5, "inicio": "14:00", "fin": "15:30"},
    {"id": 6, "inicio": "15:30", "fin": "17:00"},
    {"id": 7, "inicio": "17:00", "fin": "18:30"},
    {"id": 8, "inicio": "18:30", "fin": "20:00"},
    {"id": 9, "inicio": "20:00", "fin": "21:30"},
]
app = Flask(__name__)
app.secret_key = "clave_secreta_para_sesiones"  # cámbiala por algo seguro en producción

# -------------------------
# Configuración de correo
# -------------------------
# Rellena con tu cuenta y contraseña de aplicación (recomendado para Gmail).
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = "nicolasmartinez890.nm@gmail.com"            # <-- cambiar
app.config['MAIL_PASSWORD'] = "nfbt mnyw kbkv taek"         # <-- cambiar
app.config['MAIL_DEFAULT_SENDER'] = "nicolasmartinez890.nm@gmail.com"
mail = Mail(app)

# -------------------------
# Rutas: Inicio / Auth
# -------------------------
@app.route("/")
def index():
    return render_template("index.html")

# Registro
@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "GET":
        return render_template("registro.html")

    nombre = request.form["nombre"]
    correo = request.form["correo"]
    telefono = request.form.get("telefono")
    password = request.form["password"]
    password_hash = generate_password_hash(password)

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO usuarios (nombre, correo, telefono, password_hash)
            VALUES (%s, %s, %s, %s)
        """, (nombre, correo, telefono, password_hash))
        conn.commit()
        flash("Registro exitoso. Ya puedes iniciar sesión.", "success")
        return redirect("/login")
    except Exception as e:
        # si falla (correo duplicado u otro) regresamos al formulario con error
        flash("El correo ya está registrado o ocurrió un error.", "error")
        return render_template("registro.html", error="El correo ya está registrado.")
    finally:
        cursor.close()
        conn.close()

# Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    correo = request.form["correo"]
    password = request.form["password"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM usuarios WHERE correo = %s", (correo,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if not user:
        return render_template("login.html", error="El correo no está registrado.")

    if not check_password_hash(user["password_hash"], password):
        return render_template("login.html", error="Contraseña incorrecta.")

    # Guardar datos en sesión (incluimos correo para envío)
    session["user_id"] = user["id"]
    session["nombre"] = user["nombre"]
    session["rol"] = user.get("rol", "usuario")
    session["correo"] = user["correo"]

    if session["rol"] == "admin":
        return redirect("/admin")
    else:
        return redirect("/usuario")
    
    

# Logout opcional
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# -------------------------
# Rutas: Salas (CRUD)
# -------------------------
@app.route("/salas")
def salas_list():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if session.get("rol") == "admin":
        # Admin ve TODAS las salas
        cursor.execute("SELECT * FROM salas ORDER BY activo DESC, nombre")
    else:
        # Usuarios normales solo ven salas activas
        cursor.execute("SELECT * FROM salas WHERE activo = 1 ORDER BY nombre")

    salas = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("salas.html", salas=salas)

@app.route("/salas/nueva", methods=["GET", "POST"])
def sala_nueva():
    if "rol" not in session or session["rol"] != "admin":
        flash("Acceso denegado.", "error")
        return redirect(url_for("salas_list"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener residencias activas
    cursor.execute("SELECT id, nombre FROM residencias WHERE activo = 1 ORDER BY nombre")
    residencias = cursor.fetchall()

    if request.method == "GET":
        cursor.close()
        conn.close()
        return render_template("sala_form.html", sala=None, residencias=residencias)

    # POST
    nombre = request.form.get("nombre")
    descripcion = request.form.get("descripcion")
    capacidad = request.form.get("capacidad") or 1
    direccion = request.form.get("direccion")
    residencia_id = request.form.get("residencia_id")

    cursor2 = conn.cursor()
    cursor2.execute("""
        INSERT INTO salas (nombre, descripcion, capacidad, direccion, residencia_id, activo)
        VALUES (%s, %s, %s, %s, %s, 1)
    """, (nombre, descripcion, capacidad, direccion, residencia_id))

    conn.commit()
    cursor2.close()
    cursor.close()
    conn.close()

    flash("Sala creada correctamente.", "success")
    return redirect(url_for("salas_list"))


@app.route("/salas/<int:sala_id>/editar", methods=["GET", "POST"])
def sala_editar(sala_id):
    if "user_id" not in session or session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Sala
    cursor.execute("SELECT * FROM salas WHERE id = %s", (sala_id,))
    sala = cursor.fetchone()

    # Residencias
    cursor.execute("SELECT id, nombre FROM residencias WHERE activo = 1 ORDER BY nombre")
    residencias = cursor.fetchall()

    if request.method == "POST":
        nombre = request.form["nombre"]
        descripcion = request.form["descripcion"]
        capacidad = request.form["capacidad"]
        residencia_id = request.form["residencia_id"]

        cursor2 = conn.cursor()
        cursor2.execute("""
            UPDATE salas
            SET nombre=%s, descripcion=%s, capacidad=%s, residencia_id=%s
            WHERE id=%s
        """, (nombre, descripcion, capacidad, residencia_id, sala_id))

        conn.commit()
        cursor2.close()
        conn.close()

        flash("Sala actualizada correctamente.", "success")
        return redirect("/salas")

    cursor.close()
    conn.close()
    return render_template("sala_editar.html", sala=sala, residencias=residencias)

@app.route("/salas/<int:sala_id>/eliminar", methods=["POST"])
def sala_eliminar(sala_id):
    if "rol" not in session or session["rol"] != "admin":
        flash("Acceso denegado.", "error")
        return redirect(url_for("salas_list"))

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE salas SET activo = 0 WHERE id = %s", (sala_id,))
    conn.commit()
    cursor.close()
    conn.close()

    flash("Sala deshabilitada.", "success")
    return redirect(url_for("salas_list"))

@app.route("/salas/<int:sala_id>/confirmar", methods=["POST"])
def confirmar_reserva(sala_id):

    fecha = request.form.get("fecha")
    horario_id = request.form.get("horario_id")

    # Guardamos temporalmente el equipamiento seleccionado
    equip_seleccionado = {}
    for key, val in request.form.items():
        if key.startswith("eq_") and int(val) > 0:
            equip_id = key.replace("eq_", "")
            equip_seleccionado[equip_id] = int(val)

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM salas WHERE id = %s", (sala_id,))
    sala = cursor.fetchone()

    cursor.execute("SELECT * FROM horarios WHERE id = %s", (horario_id,))
    horario = cursor.fetchone()

    # Obtener detalles del equipamiento
    equipos_detalle = []
    for eq_id, cantidad in equip_seleccionado.items():
        cursor.execute("SELECT nombre FROM equipamiento WHERE id = %s", (eq_id,))
        eq_info = cursor.fetchone()
        eq_info["cantidad"] = cantidad
        equipos_detalle.append(eq_info)

    cursor.close()
    conn.close()

    return render_template(
        "reserva_confirmar.html",
        sala=sala,
        fecha=fecha,
        horario=horario,
        equipamiento=equipos_detalle,
        equip_seleccionado=equip_seleccionado
    )
    
@app.route("/salas/<int:sala_id>/desactivar")
def sala_desactivar(sala_id):
    if "user_id" not in session or session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("UPDATE salas SET activo = 0 WHERE id = %s", (sala_id,))
    conn.commit()

    cursor.close()
    conn.close()

    flash("Sala desactivada.", "success")
    return redirect("/salas")


@app.route("/salas/<int:sala_id>/activar", methods=["POST"])
def sala_activar(sala_id):
    if "rol" not in session or session["rol"] != "admin":
        flash("Acceso denegado.", "error")
        return redirect("/salas")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE salas SET activo = 1 WHERE id = %s", (sala_id,))
    conn.commit()
    cursor.close()
    conn.close()

    flash("Sala activada correctamente.", "success")
    return redirect("/salas")

@app.route("/salas/<int:sala_id>/bloques_ocupados")
def bloques_ocupados(sala_id):
    fecha = request.args.get("fecha")

    if not fecha:
        return {"bloques": []}

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT bloque_id
        FROM reservas
        WHERE sala_id = %s
        AND fecha = %s
        AND estado = 'confirmada'
    """, (sala_id, fecha))

    bloques = [r["bloque_id"] for r in cursor.fetchall()]

    cursor.close()
    conn.close()

    return {"bloques": bloques}
# -------------------------
# Rutas: Equipamiento (CRUD)
# -------------------------

@app.route("/admin/equipamiento/nuevo/<int:residencia_id>", methods=["GET", "POST"])
def equip_nuevo(residencia_id):

    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener residencia
    cursor.execute("SELECT * FROM residencias WHERE id = %s", (residencia_id,))
    residencia = cursor.fetchone()

    if not residencia:
        flash("Residencia no encontrada", "error")
        return redirect("/admin/equipamiento")

    if request.method == "POST":
        nombre = request.form["nombre"]
        descripcion = request.form["descripcion"]
        cantidad_total = request.form["cantidad_total"]

        cursor.execute("""
            INSERT INTO equipamiento
            (nombre, descripcion, cantidad_total, cantidad_mantenimiento, activo, residencia_id)
            VALUES (%s, %s, %s, 0, 1, %s)
        """, (nombre, descripcion, cantidad_total, residencia_id))

        conn.commit()
        cursor.close()
        conn.close()

        flash("Equipamiento creado correctamente.", "success")
        return redirect(f"/admin/equipamiento/residencia/{residencia_id}")

    cursor.close()
    conn.close()

    return render_template(
        "equip_nuevo.html",
        residencia=residencia
    )
    
@app.route("/admin/equipamiento/nuevo/<int:residencia_id>", methods=["GET", "POST"])
def admin_equip_nuevo(residencia_id):

    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener residencia
    cursor.execute("SELECT id, nombre FROM residencias WHERE id=%s", (residencia_id,))
    residencia = cursor.fetchone()

    if not residencia:
        flash("Residencia no encontrada", "error")
        return redirect("/admin/equipamiento")

    if request.method == "POST":
        nombre = request.form["nombre"]
        descripcion = request.form["descripcion"]
        cantidad_total = request.form["cantidad_total"]

        cursor2 = conn.cursor()
        cursor2.execute("""
            INSERT INTO equipamiento 
            (nombre, descripcion, cantidad_total, cantidad_mantenimiento, activo, residencia_id)
            VALUES (%s, %s, %s, 0, 1, %s)
        """, (nombre, descripcion, cantidad_total, residencia_id))

        conn.commit()
        cursor2.close()
        cursor.close()
        conn.close()

        flash("Equipamiento creado correctamente.", "success")
        return redirect(f"/admin/equipamiento/residencia/{residencia_id}")

    cursor.close()
    conn.close()

    return render_template(
        "admin_equip_nuevo.html",
        residencia=residencia
    )

@app.route("/equipamiento/<int:item_id>/editar", methods=["GET", "POST"])
def equip_editar(item_id):

    if "user_id" not in session or session.get("rol") != "admin":
        flash("Acceso denegado.", "error")
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener item
    cursor.execute("SELECT * FROM equipamiento WHERE id = %s", (item_id,))
    item = cursor.fetchone()

    if not item:
        flash("Equipamiento no encontrado.", "error")
        return redirect("/equipamiento")

    # Procesar POST
    if request.method == "POST":
        nombre = request.form["nombre"]
        descripcion = request.form["descripcion"]
        cantidad_total = request.form["cantidad_total"]

        cursor2 = conn.cursor()
        cursor2.execute("""
            UPDATE equipamiento
            SET nombre = %s, descripcion = %s, cantidad_total = %s
            WHERE id = %s
        """, (nombre, descripcion, cantidad_total, item_id))

        conn.commit()
        cursor2.close()
        conn.close()

        flash("Equipamiento actualizado.", "success")
        return redirect("/equipamiento")

    cursor.close()
    conn.close()

    return render_template("equip_editar.html", item=item)

# -------------------------
# Rutas: Reservas
# -------------------------
@app.route("/reservar")
def reservar_region():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM regiones ORDER BY nombre")
    regiones = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("reservar_region.html", regiones=regiones)


@app.route("/salas/<int:sala_id>/reservar")
def sala_reservar(sala_id):

    if "user_id" not in session:
        return redirect("/login")

    fecha = request.args.get("fecha")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM salas WHERE id = %s AND activo = 1", (sala_id,))
    sala = cursor.fetchone()

    bloques_ocupados = []

    if fecha:
        cursor.execute("""
            SELECT bloque_id
            FROM reservas
            WHERE sala_id = %s
            AND fecha = %s
            AND estado = 'confirmada'
        """, (sala_id, fecha))

        bloques_ocupados = [r["bloque_id"] for r in cursor.fetchall()]

    cursor.close()
    conn.close()

    return render_template(
        "sala_reservar.html",
        sala=sala,
        bloques=BLOQUES_HORARIO,
        bloques_ocupados=bloques_ocupados,
        fecha_seleccionada=fecha
    )
    
@app.route("/reservar/region/<int:region_id>")
def reservar_comuna(region_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM comunas
        WHERE region_id = %s
        ORDER BY nombre
    """, (region_id,))
    comunas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("reservar_comuna.html", comunas=comunas)

@app.route("/reservar/comuna/<int:comuna_id>")
def reservar_residencia(comuna_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener comuna
    cursor.execute("SELECT * FROM comunas WHERE id = %s", (comuna_id,))
    comuna = cursor.fetchone()

    # Obtener residencias activas de la comuna
    cursor.execute("""
        SELECT id, nombre, direccion
        FROM residencias
        WHERE comuna_id = %s
    """, (comuna_id,))
    residencias = cursor.fetchall()

    # Obtener salas por residencia
    for r in residencias:
        cursor.execute("""
            SELECT id, nombre, capacidad
            FROM salas
            WHERE residencia_id = %s 
            ORDER BY nombre
        """, (r["id"],))
        r["salas"] = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "reservar_residencia.html",
        comuna=comuna,
        residencias=residencias
    )
@app.route("/reservar/residencia/<int:residencia_id>")
def reservar_sala(residencia_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM salas
        WHERE residencia_id = %s AND activo = 1
    """, (residencia_id,))
    salas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("reservar_sala.html", salas=salas)

@app.route("/salas/<int:sala_id>/reservar/continuar", methods=["POST"])
def sala_reservar_continuar(sala_id):

    fecha = request.form.get("fecha")
    bloque_id = request.form.get("bloque_id")

    # 🔴 VALIDACIÓN CLAVE
    if not fecha or not bloque_id:
        flash("Debe seleccionar una fecha y un bloque horario.", "error")
        return redirect(f"/salas/{sala_id}/reservar")

    bloque_id = int(bloque_id)

    # Datos del bloque seleccionado
    bloque = next((b for b in BLOQUES_HORARIO if b["id"] == bloque_id), None)
    hora_inicio = bloque["inicio"]
    hora_fin = bloque["fin"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # -----------------------------
    # 1️⃣ Validar que la sala NO esté ocupada en ese bloque
    # -----------------------------
    cursor.execute("""
        SELECT *
        FROM reservas
        WHERE sala_id = %s AND fecha = %s
        AND (
            (hora_inicio < %s AND hora_fin > %s) OR
            (hora_inicio < %s AND hora_fin > %s)
        )
    """, (sala_id, fecha, hora_fin, hora_inicio, hora_inicio, hora_fin))

    conflicto = cursor.fetchone()
    if conflicto:
        cursor.close()
        conn.close()
        flash("Este bloque horario ya está reservado.", "error")
        return redirect(f"/salas/{sala_id}/reservar")

    # -----------------------------
    # 2️⃣ Obtener sala
    # -----------------------------
    cursor.execute("SELECT * FROM salas WHERE id = %s", (sala_id,))
    sala = cursor.fetchone()

    # -----------------------------
    # 3️⃣ Obtener equipamiento del recinto (incluye mantenimiento)
    # -----------------------------
    cursor.execute("""
        SELECT id, nombre, cantidad_total, cantidad_mantenimiento
        FROM equipamiento
        WHERE activo = 1
    """)
    equipamiento = cursor.fetchall()

    # -----------------------------
    # 4️⃣ Calcular disponibilidad real por bloque
    # (total - mantenimiento - ya usado en ese bloque)
    # -----------------------------
    equipamiento_disponible = []

    for item in equipamiento:
        cursor.execute("""
            SELECT COALESCE(SUM(re.cantidad), 0) AS usado
            FROM reserva_equipamiento re
            JOIN reservas r ON r.id = re.reserva_id
            WHERE r.fecha = %s
            AND re.equipamiento_id = %s
            AND (
                (r.hora_inicio < %s AND r.hora_fin > %s) OR
                (r.hora_inicio < %s AND r.hora_fin > %s)
            )
        """, (fecha, item["id"], hora_fin, hora_inicio, hora_inicio, hora_fin))

        usado = cursor.fetchone()["usado"] or 0
        en_mantencion = item.get("cantidad_mantenimiento", 0) or 0

        disponible = item["cantidad_total"] - en_mantencion - usado
        if disponible < 0:
            disponible = 0

        equipamiento_disponible.append({
            "id": item["id"],
            "nombre": item["nombre"],
            "cantidad_total": item["cantidad_total"],
            "cantidad_mantenimiento": en_mantencion,
            "disponible": disponible
        })

    cursor.close()
    conn.close()

    # -----------------------------
    # 5️⃣ Enviar datos a la plantilla
    # -----------------------------
    return render_template(
        "reserva_confirmar.html",
        sala=sala,
        fecha=fecha,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        equipamiento=equipamiento_disponible,
        bloque_id=bloque_id
    )
@app.route("/reservas/<int:reserva_id>/confirmacion")
def reserva_confirmacion(reserva_id):

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Datos de la reserva
    cursor.execute("""
        SELECT r.*, 
               u.nombre AS usuario,
               u.correo AS correo_usuario,
               s.nombre AS sala,
               s.id AS sala_id
        FROM reservas r
        JOIN usuarios u ON u.id = r.usuario_id
        JOIN salas s ON s.id = r.sala_id
        WHERE r.id = %s
    """, (reserva_id,))
    reserva = cursor.fetchone()

    # Equipamiento reservado
    cursor.execute("""
        SELECT e.nombre, re.cantidad
        FROM reserva_equipamiento re
        JOIN equipamiento e ON e.id = re.equipamiento_id
        WHERE re.reserva_id = %s
    """, (reserva_id,))
    equipamiento = cursor.fetchall()

    cursor.close()
    conn.close()

    if not reserva:
        flash("Reserva no encontrada.", "error")
        return redirect("/usuario")

    return render_template(
        "reserva_confirmada.html",
        reserva=reserva,
        equipamiento=equipamiento
    )

@app.route("/reservas/<int:reserva_id>/cancelar")
def cancelar_reserva(reserva_id):
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener reserva
    cursor.execute("""
        SELECT r.*, s.nombre AS sala
        FROM reservas r
        JOIN salas s ON s.id = r.sala_id
        WHERE r.id = %s AND r.usuario_id = %s
    """, (reserva_id, user_id))
    
    reserva = cursor.fetchone()

    if not reserva:
        cursor.close()
        conn.close()
        flash("Reserva no encontrada.", "error")
        return redirect("/usuario")

    # Validar si ya está cancelada o expirada
    if reserva["estado"] != "confirmada":
        cursor.close()
        conn.close()
        flash("Esta reserva no puede ser cancelada.", "error")
        return redirect("/usuario")

    # Validar si la fecha ya pasó
    from datetime import datetime, timedelta

    hoy = datetime.now().date()
    if reserva["fecha"] < hoy:
        cursor.close()
        conn.close()
        flash("No se puede cancelar una reserva pasada.", "error")
        return redirect("/usuario")

    # Validación adicional → NO cancelar si falta menos de 1 hora
    fecha_reserva = reserva["fecha"]
    hora_inicio = reserva["hora_inicio"]
    dt_reserva = datetime.combine(fecha_reserva, hora_inicio)
    ahora = datetime.now()

    if dt_reserva - ahora <= timedelta(hours=1):
        cursor.close()
        conn.close()
        flash("No se puede cancelar con menos de 1 hora de anticipación.", "error")
        return redirect("/usuario")

    # Actualizar estado
    cursor.execute("""
        UPDATE reservas
        SET estado = 'cancelada'
        WHERE id = %s
    """, (reserva_id,))
    conn.commit()

    cursor.close()
    conn.close()

    flash("La reserva fue cancelada correctamente.", "success")
    return redirect("/usuario")

@app.route("/reservas/<int:reserva_id>/cancelar/confirmar", methods=["POST"])
def cancelar_reserva_confirmar(reserva_id):
    if "user_id" not in session:
        return redirect("/login")

    usuario_id = session["user_id"]
    correo_usuario = session.get("correo")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener información completa antes de cancelar
    cursor.execute("""
        SELECT r.*, s.nombre AS sala, u.nombre AS usuario
        FROM reservas r
        JOIN salas s ON s.id = r.sala_id
        JOIN usuarios u ON u.id = r.usuario_id
        WHERE r.id = %s AND r.usuario_id = %s
    """, (reserva_id, usuario_id))
    reserva = cursor.fetchone()

    if not reserva:
        cursor.close()
        conn.close()
        flash("Reserva no encontrada.", "error")
        return redirect("/usuario")

    # Obtener equipamiento reservado
    cursor.execute("""
        SELECT e.nombre, re.cantidad
        FROM reserva_equipamiento re
        JOIN equipamiento e ON e.id = re.equipamiento_id
        WHERE re.reserva_id = %s
    """, (reserva_id,))
    equipamiento = cursor.fetchall()

    # Cancelar reserva
    cursor2 = conn.cursor()
    cursor2.execute("""
        UPDATE reservas
        SET estado = 'cancelada'
        WHERE id = %s AND usuario_id = %s
    """, (reserva_id, usuario_id))
    conn.commit()

    cursor.close()
    cursor2.close()
    conn.close()

    # Enviar correo al usuario
    enviar_correo_cancelacion(
        nombre_usuario=reserva["usuario"],
        fecha=reserva["fecha"],
        hora_inicio=reserva["hora_inicio"],
        hora_fin=reserva["hora_fin"],
        sala=reserva["sala"],
        equipamiento=equipamiento,
        correo_destino=correo_usuario
    )

    flash("La reserva fue cancelada correctamente. Se envió un correo de confirmación.", "success")
    return redirect("/usuario")

def enviar_correo_confirmacion(reserva_id):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT r.id, r.fecha, r.hora_inicio, r.hora_fin,
                   u.correo, u.nombre AS usuario,
                   s.nombre AS sala
            FROM reservas r
            JOIN usuarios u ON u.id = r.usuario_id
            JOIN salas s ON s.id = r.sala_id
            WHERE r.id = %s
        """, (reserva_id,))
        reserva = cursor.fetchone()

        if not reserva:
            raise ValueError("Reserva no encontrada")

        cursor.execute("""
            SELECT e.nombre, re.cantidad
            FROM reserva_equipamiento re
            JOIN equipamiento e ON e.id = re.equipamiento_id
            WHERE re.reserva_id = %s
        """, (reserva_id,))
        equipamiento = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    cuerpo = f"""Hola {reserva['usuario']},

Tu reserva ha sido CONFIRMADA exitosamente.

Sala: {reserva['sala']}
Fecha: {reserva['fecha']}
Horario: {reserva['hora_inicio']} - {reserva['hora_fin']}

Equipamiento solicitado:
"""

    if equipamiento:
        for item in equipamiento:
            cuerpo += f"- {item['nombre']}: {item['cantidad']}\n"
    else:
        cuerpo += "Sin equipamiento adicional.\n"

    cuerpo += "\nGracias por usar ReservApp."

    msg = Message(
        subject="Confirmación de Reserva – ReservApp",
        recipients=[reserva["correo"]],
        body=cuerpo
    )

    mail.send(msg)
@app.route("/reservas/guardar", methods=["POST"])
def guardar_reserva():

    # ------------- 1) Requisitos básicos -------------
    if "user_id" not in session:
        flash("Debe iniciar sesión.", "error")
        return redirect("/login")

    usuario_id = session["user_id"]
    sala_id = request.form.get("sala_id")
    fecha = request.form.get("fecha")
    hora_inicio = request.form.get("hora_inicio")
    hora_fin = request.form.get("hora_fin")
    bloque_id = request.form.get("bloque_id")

    try:
        sala_id = int(sala_id)
    except:
        flash("Sala inválida.", "error")
        return redirect("/salas")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # ------------- 2) Validar conflicto de sala -------------
    cursor.execute("""
        SELECT 1
        FROM reservas
        WHERE sala_id = %s AND fecha = %s
          AND (
            (hora_inicio < %s AND hora_fin > %s) OR
            (hora_inicio < %s AND hora_fin > %s) OR
            (hora_inicio = %s AND hora_fin = %s)
          )
        LIMIT 1
    """, (sala_id, fecha, hora_fin, hora_inicio, hora_inicio, hora_fin, hora_inicio, hora_fin))

    if cursor.fetchone():
        cursor.close()
        conn.close()
        flash("La sala ya está ocupada en ese bloque horario.", "error")
        return redirect(f"/salas/{sala_id}/reservar")

    # ------------- 3) Validar stock de equipamiento (incluye mantenimiento) -------------
    cursor.execute("""
        SELECT id, nombre, cantidad_total, cantidad_mantenimiento
        FROM equipamiento
        WHERE activo = 1
    """)
    equip_list = cursor.fetchall()

    errores_stock = []
    stock_checks = []

    for item in equip_list:
        key = f"eq_{item['id']}"
        try:
            cantidad_solicitada = int(request.form.get(key, 0) or 0)
        except ValueError:
            cantidad_solicitada = 0

        if cantidad_solicitada > 0:

            # Calcular cuanto está reservado en ese mismo bloque
            cursor.execute("""
                SELECT COALESCE(SUM(re.cantidad), 0) AS usado
                FROM reserva_equipamiento re
                JOIN reservas r ON r.id = re.reserva_id
                WHERE re.equipamiento_id = %s
                  AND r.fecha = %s
                  AND (
                    (r.hora_inicio < %s AND r.hora_fin > %s) OR
                    (r.hora_inicio < %s AND r.hora_fin > %s) OR
                    (r.hora_inicio = %s AND r.hora_fin = %s)
                  )
            """, (item["id"], fecha, hora_fin, hora_inicio, hora_inicio, hora_fin, hora_inicio, hora_fin))

            usado = cursor.fetchone()["usado"] or 0
            en_mantencion = item.get("cantidad_mantenimiento", 0) or 0

            disponible_real = item["cantidad_total"] - en_mantencion - usado

            if cantidad_solicitada > disponible_real:
                errores_stock.append(
                    f"No hay suficiente '{item['nombre']}' — disponible: {disponible_real}, solicitaste: {cantidad_solicitada}"
                )
            else:
                stock_checks.append({
                    "equip_id": item["id"],
                    "cantidad": cantidad_solicitada
                })

    if errores_stock:
        for msg in errores_stock:
            flash(msg, "error")
        cursor.close()
        conn.close()
        return redirect(f"/salas/{sala_id}/reservar")

    # ------------- 4) Insertar reserva -------------
    cursor2 = conn.cursor()
    cursor2.execute("""
        INSERT INTO reservas (usuario_id, sala_id, fecha, hora_inicio, hora_fin, estado, bloque_id)
        VALUES (%s, %s, %s, %s, %s, 'confirmada', %s)
    """, (usuario_id, sala_id, fecha, hora_inicio, hora_fin, bloque_id))
    conn.commit()

    reserva_id = cursor2.lastrowid

    # ------------- 5) Insertar equipamiento -------------
    for s in stock_checks:
        cursor2.execute("""
            INSERT INTO reserva_equipamiento (reserva_id, equipamiento_id, cantidad)
            VALUES (%s, %s, %s)
        """, (reserva_id, s["equip_id"], s["cantidad"]))
    conn.commit()

    cursor2.close()
    cursor.close()
    conn.close()

    # ------------- 6) Enviar correo -------------
    try:
        enviar_correo_confirmacion(reserva_id)
    except Exception as e:
        print("❌ Error enviando correo:", e)
        flash("Reserva guardada, pero hubo problemas enviando el correo.", "error")

    flash("Reserva confirmada con éxito.", "success")
    return redirect(f"/reservas/{reserva_id}/confirmacion")


@app.route("/salas/<int:sala_id>/horarios/nuevo", methods=["POST"])
def horario_nuevo(sala_id):
    if "rol" not in session or session["rol"] != "admin":
        flash("Acceso denegado.", "error")
        return redirect("/salas")

    hora_inicio = request.form["hora_inicio"]
    hora_fin = request.form["hora_fin"]

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO horarios (sala_id, hora_inicio, hora_fin)
        VALUES (%s, %s, %s)
    """, (sala_id, hora_inicio, hora_fin))

    conn.commit()
    cursor.close()
    conn.close()

    flash("Horario agregado correctamente.", "success")
    return redirect(f"/salas/{sala_id}/horarios")

@app.route("/perfil")
def perfil():
    if "user_id" not in session:
        return redirect("/login")

    usuario_id = session["user_id"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT nombre, correo, telefono
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))
    usuario = cursor.fetchone()

    cursor.close()
    conn.close()

    return render_template("perfil.html", usuario=usuario)


@app.route("/perfil/editar", methods=["GET", "POST"])
def perfil_editar():
    if "user_id" not in session:
        return redirect("/login")

    if request.method == "GET":
        return render_template("perfil_editar.html")

    nombre = request.form["nombre"]
    telefono = request.form["telefono"]
    correo = request.form["correo"]

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE usuarios
        SET nombre = %s, telefono = %s, correo = %s
        WHERE id = %s
    """, (nombre, telefono, correo, session["user_id"]))

    conn.commit()
    cursor.close()
    conn.close()

    session["nombre"] = nombre   # Actualiza la sesión

    flash("Perfil actualizado correctamente", "success")
    return redirect("/perfil")

@app.route("/perfil/cambiar_password", methods=["POST"])
def cambiar_password():
    if "user_id" not in session:
        return redirect("/login")

    usuario_id = session["user_id"]
    actual = request.form.get("password_actual")
    nueva = request.form.get("password_nueva")
    confirmar = request.form.get("password_confirmar")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT password_hash FROM usuarios WHERE id = %s", (usuario_id,))
    user = cursor.fetchone()

    # validar actual
    if not check_password_hash(user["password_hash"], actual):
        flash("La contraseña actual es incorrecta.", "error")
        return redirect("/perfil")

    if nueva != confirmar:
        flash("Las contraseñas nuevas no coinciden.", "error")
        return redirect("/perfil")

    nueva_hash = generate_password_hash(nueva)

    cursor = conn.cursor()
    cursor.execute("""
        UPDATE usuarios
        SET password_hash = %s
        WHERE id = %s
    """, (nueva_hash, usuario_id))

    conn.commit()
    cursor.close()
    conn.close()

    flash("Contraseña actualizada correctamente.", "success")
    return redirect("/perfil")

@app.route("/perfil/actualizar", methods=["POST"])
def perfil_actualizar():
    if "user_id" not in session:
        return redirect("/login")

    usuario_id = session["user_id"]
    nombre = request.form.get("nombre")
    telefono = request.form.get("telefono")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE usuarios
        SET nombre = %s, telefono = %s
        WHERE id = %s
    """, (nombre, telefono, usuario_id))
    conn.commit()

    cursor.close()
    conn.close()

    session["nombre"] = nombre  # actualiza sesión

    flash("Datos actualizados correctamente.", "success")
    return redirect("/perfil")


# -------------------------
# Funciones auxiliares
# -------------------------
def enviar_correo_reserva(nombre_usuario, fecha, hora_inicio, hora_fin, sala, equipamiento, correo_destino):
    if not correo_destino:
        return

    # Contenido del QR
    contenido_qr = f"Reserva de {nombre_usuario} - Sala {sala} el {fecha} a las {hora_inicio}"
    qr_path = generar_qr(contenido_qr, f"qr_{nombre_usuario}_{fecha}.png")

    # Crear PDF
    datos_reserva = {
        "usuario": nombre_usuario,
        "sala": sala,
        "fecha": fecha,
        "hora_inicio": hora_inicio,
        "hora_fin": hora_fin
    }

    pdf_path = generar_pdf_reserva(datos_reserva, equipamiento, qr_path,
                                   f"reserva_{nombre_usuario}_{fecha}.pdf")

    cuerpo = f"""
Hola {nombre_usuario},

Tu reserva ha sido confirmada.

Sala: {sala}
Fecha: {fecha}
Horario: {hora_inicio} a {hora_fin}

Tu archivo PDF con los detalles y el código QR está adjunto.

¡Gracias por usar el sistema!
"""

    try:
        msg = Message(
            subject="Confirmación de Reserva con QR y PDF",
            sender=app.config.get("MAIL_USERNAME"),
            recipients=[correo_destino],
            body=cuerpo
        )

        # Adjuntar PDF
        with open(pdf_path, "rb") as f:
            msg.attach(
                filename=os.path.basename(pdf_path),
                content_type="application/pdf",
                data=f.read()
            )

        mail.send(msg)
    except Exception as e:
        print("Error al enviar correo:", e)
        
def enviar_correo_cancelacion(nombre_usuario, fecha, hora_inicio, hora_fin, sala, equipamiento, correo_destino):
    if not correo_destino:
        return

    cuerpo = f"""
Hola {nombre_usuario},

Tu reserva ha sido CANCELADA.

Sala: {sala}
Fecha: {fecha}
Horario: {hora_inicio} a {hora_fin}

Equipamiento que habías solicitado:
"""

    if equipamiento:
        for item in equipamiento:
            nombre = item.get('nombre')
            cantidad = item.get('cantidad')
            cuerpo += f"- {nombre} ({cantidad})\n"
    else:
        cuerpo += "- No se había solicitado equipamiento adicional.\n"

    cuerpo += "\nGracias por informarnos. ¡Esperamos verte pronto!"

    try:
        msg = Message(
            subject="Reserva cancelada",
            sender=app.config.get("MAIL_USERNAME"),
            recipients=[correo_destino],
            body=cuerpo
        )

        mail.send(msg)
        app.logger.info(f"Correo de cancelación enviado a {correo_destino}")
    except Exception as e:
        app.logger.error(f"Error al enviar correo de cancelación: {e}")
        


@app.route("/test_mail")
def test_mail():
            try:
                msg = Message(
                    subject="Prueba de correo Flask",
                    sender=app.config['MAIL_USERNAME'],
                    recipients=["tu_correo@gmail.com"],
                    body="Hola, este es un correo de prueba del sistema de reservas."
                )
                mail.send(msg)
                return "Correo enviado correctamente."
            except Exception as e:
                return f"Error al enviar: {e}"
            


def generar_qr(contenido, nombre_archivo):
    """Genera un QR PNG y lo guarda en /static/temp/"""
    carpeta = "static/temp"

    if not os.path.exists(carpeta):
        os.makedirs(carpeta)

    ruta = os.path.join(carpeta, nombre_archivo)

    qr = qrcode.make(contenido)
    qr.save(ruta)

    return ruta
def generar_pdf_reserva(reserva, equipamiento, qr_path, archivo_pdf):
    """Genera un PDF con los datos de la reserva."""

    carpeta = "static/temp"
    if not os.path.exists(carpeta):
        os.makedirs(carpeta)

    ruta_pdf = os.path.join(carpeta, archivo_pdf)

    c = canvas.Canvas(ruta_pdf, pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 750, "Confirmación de Reserva")

    c.setFont("Helvetica", 12)
    c.drawString(50, 720, f"Usuario: {reserva['usuario']}")
    c.drawString(50, 700, f"Sala: {reserva['sala']}")
    c.drawString(50, 680, f"Fecha: {reserva['fecha']}")
    c.drawString(50, 660, f"Hora: {reserva['hora_inicio']} - {reserva['hora_fin']}")

    c.drawString(50, 630, "Equipamiento solicitado:")

    y = 610
    if equipamiento:
        for item in equipamiento:
            c.drawString(70, y, f"- {item['nombre']} ({item['cantidad']})")
            y -= 20
    else:
        c.drawString(70, y, "- No se solicitó equipamiento adicional.")

    # Insertar QR
    if qr_path:
        c.drawImage(qr_path, 400, 600, width=150, height=150)

    c.showPage()
    c.save()

    return ruta_pdf
# -------------------------
# Paneles
# -------------------------
@app.route("/usuario")
def usuario_dashboard():
    if "user_id" not in session:
        return redirect("/login")

    usuario_id = session["user_id"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener reservas ACTIVAS (futuras o de hoy)
    cursor.execute("""
        SELECT r.*, s.nombre AS sala
        FROM reservas r
        JOIN salas s ON s.id = r.sala_id
        WHERE r.usuario_id = %s
        AND r.fecha >= CURDATE()
        ORDER BY r.fecha, r.hora_inicio
    """, (usuario_id,))
    reservas_activas = cursor.fetchall()

    # Obtener reservas PASADAS (historial)
    cursor.execute("""
        SELECT r.*, s.nombre AS sala
        FROM reservas r
        JOIN salas s ON s.id = r.sala_id
        WHERE r.usuario_id = %s
        AND r.fecha < CURDATE()
        ORDER BY r.fecha DESC
    """, (usuario_id,))
    historial = cursor.fetchall()

    # Obtener equipamiento por reserva
    for r in reservas_activas + historial:
        cursor.execute("""
            SELECT e.nombre, re.cantidad
            FROM reserva_equipamiento re
            JOIN equipamiento e ON e.id = re.equipamiento_id
            WHERE re.reserva_id = %s
        """, (r["id"],))
        r["equipamiento"] = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "usuario_dashboard.html",
        nombre=session["nombre"],
        reservas_activas=reservas_activas,
        historial=historial,
        total_activas=len(reservas_activas)
    )

@app.route("/usuario/historial")
def usuario_historial():
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener reservas del usuario
    cursor.execute("""
        SELECT r.id, r.fecha, r.hora_inicio, r.hora_fin, r.estado,
               s.nombre AS sala
        FROM reservas r
        JOIN salas s ON s.id = r.sala_id
        WHERE r.usuario_id = %s
        ORDER BY r.fecha DESC
    """, (user_id,))
    
    reservas = cursor.fetchall()

    cursor.close()
    conn.close()

    # Detectar reservas expiradas (ya pasó la fecha)
    hoy = datetime.now().date()

    for r in reservas:
        fecha_reserva = r["fecha"]
        if fecha_reserva < hoy and r["estado"] == "confirmada":
            r["estado"] = "expirada"

    return render_template("historial.html", reservas=reservas, nombre=session["nombre"])

@app.route("/admin")
def admin_dashboard():
    if "user_id" not in session:
        return redirect("/login")
    if session["rol"] != "admin":
        return "Acceso denegado"
    return render_template("admin_dashboard.html")

@app.route("/admin/reportes/equipamiento")
def admin_reportes_equipamiento():
    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # --- TOP 3 EQUIPAMIENTO MÁS USADO ---
    cursor.execute("""
        SELECT e.nombre, SUM(re.cantidad) AS total_usado
        FROM reserva_equipamiento re
        JOIN equipamiento e ON e.id = re.equipamiento_id
        GROUP BY e.id, e.nombre
        ORDER BY total_usado DESC
        LIMIT 3
    """)
    top3 = cursor.fetchall()

    # --- USO TOTAL POR EQUIPAMIENTO (para gráfico donut) ---
    cursor.execute("""
        SELECT e.nombre, SUM(re.cantidad) AS total_usado
        FROM reserva_equipamiento re
        JOIN equipamiento e ON e.id = re.equipamiento_id
        GROUP BY e.id, e.nombre
        ORDER BY e.nombre
    """)
    donut_data = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_reportes_equipamiento.html",
        top3=top3,
        donut_data=donut_data
    )

@app.route("/admin/salas")
def admin_salas():
    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM salas ORDER BY nombre")
    salas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin_salas.html", salas=salas)

@app.route("/admin/ubicacion")
def admin_ubicacion():
    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM regiones ORDER BY nombre")
    regiones = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("admin_ubicacion.html", regiones=regiones)

@app.route("/admin/ubicacion/region/<int:region_id>")
def admin_ubicacion_region(region_id):

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM regiones WHERE id = %s", (region_id,))
    region = cursor.fetchone()

    cursor.execute("""
        SELECT * FROM comunas 
        WHERE region_id = %s 
        ORDER BY nombre
    """, (region_id,))
    comunas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin_comunas.html", region=region, comunas=comunas)

@app.route("/admin/ubicacion/comuna/<int:comuna_id>")
def admin_ubicacion_comuna(comuna_id):

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Datos de la comuna
    cursor.execute("SELECT * FROM comunas WHERE id = %s", (comuna_id,))
    comuna = cursor.fetchone()

    # Residencias de la comuna
    cursor.execute("""
        SELECT * FROM residencias 
        WHERE comuna_id = %s AND activo = 1
        ORDER BY nombre
    """, (comuna_id,))
    residencias = cursor.fetchall()

    # SALAS dentro de cada residencia
    for r in residencias:
        cursor.execute("""
            SELECT * 
            FROM salas 
            WHERE residencia_id = %s
        """, (r["id"],))
        r["salas"] = cursor.fetchall()
    
    cursor.close()
    conn.close()

    return render_template(
        "admin_residencias.html",
        comuna=comuna,
        residencias=residencias
    )

@app.route("/admin/reservas", methods=["GET", "POST"])
def admin_reservas_dia():
    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    # Fecha seleccionada
    fecha = request.form.get("fecha")

    # Si no seleccionó fecha, usar la de hoy
    if not fecha:
        from datetime import date
        fecha = date.today().isoformat()

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT 
            r.id,
            r.fecha,
            r.hora_inicio,
            r.hora_fin,
            r.estado,
            u.nombre AS usuario,
            s.nombre AS sala
        FROM reservas r
        JOIN usuarios u ON u.id = r.usuario_id
        JOIN salas s ON s.id = r.sala_id
        WHERE r.fecha = %s
        ORDER BY r.hora_inicio
    """, (fecha,))
    
    reservas = cursor.fetchall()

    # Equipamiento por reserva
    for r in reservas:
        cursor.execute("""
            SELECT e.nombre, re.cantidad
            FROM reserva_equipamiento re
            JOIN equipamiento e ON e.id = re.equipamiento_id
            WHERE re.reserva_id = %s
        """, (r["id"],))
        r["equipamiento"] = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin_reservas_dia.html",
                           reservas=reservas,
                           fecha=fecha)
    
@app.route("/admin/residencias/nueva/<int:comuna_id>", methods=["GET", "POST"])
def residencias_nueva(comuna_id):

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    if request.method == "GET":
        return render_template("residencia_form.html", comuna_id=comuna_id)

    nombre = request.form["nombre"]
    direccion = request.form["direccion"]

    conn = get_connection()
    cursor = conn.cursor()

    # 1️⃣ Crear residencia
    cursor.execute("""
        INSERT INTO residencias (nombre, direccion, comuna_id, activo)
        VALUES (%s, %s, %s, 1)
    """, (nombre, direccion, comuna_id))
    conn.commit()

    residencia_id = cursor.lastrowid

    # 2️⃣ Crear 2 salas automáticamente para esa residencia
    cursor.execute("""
        INSERT INTO salas (nombre, descripcion, capacidad, activo, residencia_id)
        VALUES 
        (%s, 'Sala estándar', 15, 1, %s),
        (%s, 'Sala estándar', 15, 1, %s)
    """, (
        f"Sala 1 - {nombre}", residencia_id,
        f"Sala 2 - {nombre}", residencia_id
    ))
    conn.commit()

    cursor.close()
    conn.close()

    flash("Residencia y salas creadas correctamente.", "success")
    return redirect(f"/admin/ubicacion/comuna/{comuna_id}")

@app.route("/admin/residencias/<int:residencia_id>/editar", methods=["GET", "POST"])
def residencia_editar(residencia_id):

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM residencias WHERE id = %s", (residencia_id,))
    residencia = cursor.fetchone()

    if request.method == "GET":
        return render_template("residencia_editar.html", residencia=residencia)

    nombre = request.form["nombre"]
    direccion = request.form["direccion"]

    cursor2 = conn.cursor()
    cursor2.execute("""
        UPDATE residencias 
        SET nombre=%s, direccion=%s
        WHERE id=%s
    """, (nombre, direccion, residencia_id))

    conn.commit()
    cursor2.close()
    cursor.close()
    conn.close()

    flash("Residencia actualizada.", "success")
    return redirect(f"/admin/ubicacion/comuna/{residencia['comuna_id']}")

@app.route("/admin/residencias/<int:residencia_id>/eliminar", methods=["POST"])
def residencia_eliminar(residencia_id):

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("UPDATE residencias SET activo = 0 WHERE id = %s", (residencia_id,))
    conn.commit()

    cursor.close()
    conn.close()

    flash("Residencia desactivada.", "success")
    return redirect("/admin/ubicacion")
    
@app.route("/admin/salas/<int:sala_id>/reservas", methods=["GET", "POST"])
def admin_ver_reservas_sala(sala_id):  
    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener sala
    cursor.execute("SELECT * FROM salas WHERE id = %s", (sala_id,))
    sala = cursor.fetchone()

    reservas = []
    fecha = None

    if request.method == "POST":
        fecha = request.form.get("fecha")

        cursor.execute("""
            SELECT r.*, u.nombre AS usuario
            FROM reservas r
            JOIN usuarios u ON u.id = r.usuario_id
            WHERE r.sala_id = %s AND r.fecha = %s
            ORDER BY r.hora_inicio
        """, (sala_id, fecha))

        reservas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_reservas_sala.html",
        sala=sala,
        reservas=reservas,
        fecha=fecha
    )
    
    
@app.route("/admin/equipamiento/region/<int:region_id>")
def admin_equipamiento_comunas(region_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT nombre FROM regiones WHERE id=%s", (region_id,))
    region = cursor.fetchone()

    cursor.execute("""
        SELECT id, nombre 
        FROM comunas 
        WHERE region_id = %s
        ORDER BY nombre
    """, (region_id,))
    comunas = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_equip_comunas.html",
        region=region,
        comunas=comunas
    )
    
@app.route("/admin/equipamiento/comuna/<int:comuna_id>")
def admin_equipamiento_residencias(comuna_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT nombre FROM comunas WHERE id=%s", (comuna_id,))
    comuna = cursor.fetchone()

    cursor.execute("""
        SELECT id, nombre
        FROM residencias
        WHERE comuna_id = %s AND activo = 1
        ORDER BY nombre
    """, (comuna_id,))
    residencias = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_equip_residencias.html",
        comuna=comuna,
        residencias=residencias
    )
    
@app.route("/admin/equipamiento/residencia/<int:residencia_id>")
def admin_equipamiento_lista(residencia_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM residencias WHERE id = %s", (residencia_id,))
    residencia = cursor.fetchone()

    cursor.execute("""
        SELECT *
        FROM equipamiento
        WHERE residencia_id = %s AND activo = 1
    """, (residencia_id,))
    equipamiento = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_equip_lista.html",
        residencia=residencia,
        equipamiento=equipamiento
    )
    
@app.route("/admin/estadisticas/zonas")
def estadisticas_zonas():

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT 
            c.nombre AS comuna,
            COUNT(r.id) AS total_reservas
        FROM reservas r
        JOIN salas s ON s.id = r.sala_id
        JOIN residencias re ON re.id = s.residencia_id
        JOIN comunas c ON c.id = re.comuna_id
        GROUP BY c.nombre
        ORDER BY total_reservas DESC
    """)
    data = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("estadisticas_zonas.html", data=data)

@app.route("/admin/equipamiento")
def admin_equipamiento_regiones():
    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT id, nombre FROM regiones ORDER BY nombre")
    regiones = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin_equip_regiones.html", regiones=regiones)

@app.route("/recuperar-password", methods=["GET", "POST"])
def recuperar_password():
    if request.method == "POST":
        flash(
            "Si el correo existe en el sistema, recibirás instrucciones para recuperar tu contraseña.",
            "success"
        )
        return redirect(url_for("login"))

    return render_template(
    "login.html",
    error=True
)
    
@app.route("/equipamiento/<int:equip_id>/mantencion", methods=["GET", "POST"])
def equip_mantencion(equip_id):

    if "rol" not in session or session["rol"] != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Obtener equipamiento
    cursor.execute("""
        SELECT id, nombre, cantidad_total, cantidad_mantenimiento
        FROM equipamiento
        WHERE id = %s
    """, (equip_id,))
    equip = cursor.fetchone()

    if not equip:
        cursor.close()
        conn.close()
        flash("Equipamiento no encontrado", "error")
        return redirect("/equipamiento")

    if request.method == "POST":
        accion = request.form.get("accion")

        if accion == "sumar" and equip["cantidad_mantenimiento"] < equip["cantidad_total"]:
            cursor.execute("""
                UPDATE equipamiento
                SET cantidad_mantenimiento = cantidad_mantenimiento + 1
                WHERE id = %s
            """, (equip_id,))

        elif accion == "restar" and equip["cantidad_mantenimiento"] > 0:
            cursor.execute("""
                UPDATE equipamiento
                SET cantidad_mantenimiento = cantidad_mantenimiento - 1
                WHERE id = %s
            """, (equip_id,))

        conn.commit()
        return redirect(f"/equipamiento/{equip_id}/mantencion")

    cursor.close()
    conn.close()

    return render_template("equip_mantencion.html", equip=equip)

@app.route("/admin/equipamiento/<int:equip_id>/desactivar")
def equip_desactivar(equip_id):

    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE equipamiento SET activo = 0 WHERE id = %s",
        (equip_id,)
    )
    conn.commit()

    cursor.close()
    conn.close()

    flash("Equipamiento desactivado", "success")
    return redirect("/admin/equipamiento")

@app.route("/admin/equipamiento/<int:equip_id>/sumar")
def equip_sumar(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        UPDATE equipamiento
        SET cantidad_total = cantidad_total + 1
        WHERE id = %s
    """, (equip_id,))
    conn.commit()

    cursor.execute("SELECT residencia_id FROM equipamiento WHERE id=%s", (equip_id,))
    residencia_id = cursor.fetchone()["residencia_id"]

    cursor.close()
    conn.close()

    return redirect(f"/admin/equipamiento/residencia/{residencia_id}")

@app.route("/admin/equipamiento/<int:equip_id>/restar")
def equip_restar(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        UPDATE equipamiento
        SET cantidad_total = GREATEST(cantidad_total - 1, 0)
        WHERE id = %s
    """, (equip_id,))
    conn.commit()

    cursor.execute("SELECT residencia_id FROM equipamiento WHERE id=%s", (equip_id,))
    residencia_id = cursor.fetchone()["residencia_id"]

    cursor.close()
    conn.close()

    return redirect(f"/admin/equipamiento/residencia/{residencia_id}")

@app.route("/admin/equipamiento/<int:equip_id>/mantencion/sumar", methods=["POST"])
def equipamiento_sumar_mantencion(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        UPDATE equipamiento
        SET cantidad_mantenimiento = cantidad_mantenimiento + 1
        WHERE id = %s
        AND cantidad_mantenimiento < cantidad_total
    """, (equip_id,))

    conn.commit()

    cursor.execute("SELECT residencia_id FROM equipamiento WHERE id = %s", (equip_id,))
    residencia_id = cursor.fetchone()["residencia_id"]

    cursor.close()
    conn.close()

    flash("Equipo enviado a mantención.", "success")
    return redirect(f"/admin/equipamiento/residencia/{residencia_id}")

@app.route("/admin/equipamiento/<int:equip_id>/mantencion/restar", methods=["POST"])
def equipamiento_restar_mantencion(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        UPDATE equipamiento
        SET cantidad_mantenimiento = cantidad_mantenimiento - 1
        WHERE id = %s
        AND cantidad_mantenimiento > 0
    """, (equip_id,))

    conn.commit()

    cursor.execute("SELECT residencia_id FROM equipamiento WHERE id = %s", (equip_id,))
    residencia_id = cursor.fetchone()["residencia_id"]

    cursor.close()
    conn.close()

    flash("Equipo retirado de mantención.", "success")
    return redirect(f"/admin/equipamiento/residencia/{residencia_id}")

@app.route("/admin/equipamiento/<int:equip_id>/actualizar", methods=["POST"])
def admin_actualizar_equipamiento(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    cantidad_total = int(request.form.get("cantidad_total", 0))
    cantidad_mantenimiento = int(request.form.get("cantidad_mantenimiento", 0))

    if cantidad_mantenimiento > cantidad_total:
        flash("La cantidad en mantención no puede ser mayor al total.", "error")
        return redirect(request.referrer)

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE equipamiento
        SET cantidad_total = %s,
            cantidad_mantenimiento = %s
        WHERE id = %s
    """, (cantidad_total, cantidad_mantenimiento, equip_id))

    conn.commit()
    cursor.close()
    conn.close()

    flash("Equipamiento actualizado correctamente.", "success")
    return redirect(request.referrer)

@app.route("/admin/equipamiento/mantencion/sumar/<int:equip_id>")
def equip_mantencion_sumar(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT cantidad_total, cantidad_mantenimiento
        FROM equipamiento
        WHERE id = %s
    """, (equip_id,))
    eq = cursor.fetchone()

    if eq and eq["cantidad_mantenimiento"] < eq["cantidad_total"]:
        cursor.execute("""
            UPDATE equipamiento
            SET cantidad_mantenimiento = cantidad_mantenimiento + 1
            WHERE id = %s
        """, (equip_id,))
        conn.commit()

    cursor.close()
    conn.close()

    return redirect(request.referrer)


@app.route("/admin/equipamiento/mantencion/restar/<int:equip_id>")
def equip_mantencion_restar(equip_id):
    if session.get("rol") != "admin":
        return redirect("/login")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT cantidad_mantenimiento
        FROM equipamiento
        WHERE id = %s
    """, (equip_id,))
    eq = cursor.fetchone()

    if eq and eq["cantidad_mantenimiento"] > 0:
        cursor.execute("""
            UPDATE equipamiento
            SET cantidad_mantenimiento = cantidad_mantenimiento - 1
            WHERE id = %s
        """, (equip_id,))
        conn.commit()

    cursor.close()
    conn.close()

    return redirect(request.referrer)



# -------------------------
# Run
# -------------------------
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)