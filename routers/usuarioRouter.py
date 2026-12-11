from flask import Blueprint, request, jsonify
from database import db
from models.personaModel import Persona
from models.usuarioModel import Usuario
from flask_jwt_extended import jwt_required, get_jwt_identity
import os
import random
import yagmail
from datetime import datetime, timedelta

usuarioRuta = Blueprint('usuarioRuta', __name__, url_prefix='/api/usuarios')

# Almacén temporal de códigos de recuperación en memoria: { correo: { "codigo": "123456", "expira": datetime } }
codigos_recuperacion = {}


# 1. SOLICITAR CÓDIGO DE RECUPERACIÓN POR CORREO
@usuarioRuta.route('/recuperar-password/solicitar', methods=['POST'])
def solicitar_recuperacion():
    datos = request.get_json() or {}
    correo = datos.get('correo', '').strip()

    if not correo:
        return jsonify({"mensaje": "El correo electrónico es obligatorio"}), 400

    persona = Persona.query.filter_by(correo=correo).first()
    if not persona or not persona.usuarios:
        return jsonify({"mensaje": "No existe un usuario registrado con ese correo"}), 404

    codigo = str(random.randint(100000, 999999))
    codigos_recuperacion[correo] = {
        "codigo": codigo,
        "expira": datetime.now() + timedelta(minutes=10)
    }

    user_email = os.getenv("USER_EMAIL")
    password_email = os.getenv("PASSWORD_EMAIL")

    if user_email and password_email:
        yag = yagmail.SMTP(user_email, password_email)
        yag.send(
            to=correo,
            subject="Código de recuperación de contraseña",
            contents=f"Hola {persona.nombres}, tu código de recuperación es: {codigo}. Expira en 10 minutos."
        )
        return jsonify({"mensaje": "Código enviado al correo electrónico"}), 200

    return jsonify({
        "mensaje": "Código generado (configura USER_EMAIL y PASSWORD_EMAIL en .env para envío real)",
        "codigoPrueba": codigo
    }), 200


# 2. VERIFICAR CÓDIGO Y CAMBIAR CONTRASEÑA
@usuarioRuta.route('/recuperar-password/cambiar', methods=['POST'])
def cambiar_password_recuperacion():
    datos = request.get_json() or {}
    correo = datos.get('correo', '').strip()
    codigo = datos.get('codigo', '').strip()
    nueva_password = datos.get('nuevaPassword', '').strip()

    if not correo or not codigo or not nueva_password:
        return jsonify({"mensaje": "Todos los campos son obligatorios"}), 400

    registro = codigos_recuperacion.get(correo)
    if not registro:
        return jsonify({"mensaje": "No hay solicitud de recuperación activa para este correo"}), 400

    if datetime.now() > registro["expira"]:
        codigos_recuperacion.pop(correo, None)
        return jsonify({"mensaje": "El código ha expirado, solicita uno nuevo"}), 400

    if registro["codigo"] != codigo:
        return jsonify({"mensaje": "El código ingresado es incorrecto"}), 400

    persona = Persona.query.filter_by(correo=correo).first()
    if not persona or not persona.usuarios:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404

    usuario = persona.usuarios
    usuario.setPassword(nueva_password)
    db.session.commit()

    codigos_recuperacion.pop(correo, None)
    return jsonify({"mensaje": "Contraseña actualizada correctamente"}), 200


# 3. CONSULTAR SI EL USUARIO ES INSTRUCTOR O APRENDIZ
@usuarioRuta.route('/consultar-rol', methods=['GET'])
def consultar_rol():
    valor = request.args.get('busqueda', '').strip()

    if not valor:
        return jsonify({"mensaje": "Debes enviar el parámetro 'busqueda' (correo, username o identificación)"}), 400

    usuario = Usuario.query.filter_by(username=valor).first()

    if not usuario:
        persona = Persona.query.filter(
            (Persona.correo == valor) | (Persona.identificacion == valor)
        ).first()
        if persona:
            usuario = persona.usuarios

    if not usuario:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404

    return jsonify({
        "idUsuario": usuario.idUsuario,
        "username": usuario.username,
        "nombres": usuario.persona.nombres if usuario.persona else "",
        "apellidos": usuario.persona.apellidos if usuario.persona else "",
        "correo": usuario.persona.correo if usuario.persona else "",
        "tipo": usuario.tipo,
        "esInstructor": usuario.tipo == "Instructor",
        "esAprendiz": usuario.tipo == "Aprendiz",
        "estado": usuario.estado
    }), 200


# 4. CONSULTAR ROL DEL USUARIO LOGUEADO CON TOKEN JWT
@usuarioRuta.route('/mi-rol', methods=['GET'])
@jwt_required()
def consultar_mi_rol():
    id_usuario = get_jwt_identity()
    usuario = Usuario.query.filter_by(idUsuario=id_usuario).first()

    if not usuario:
        return jsonify({"mensaje": "Usuario no encontrado"}), 404

    return jsonify({
        "idUsuario": usuario.idUsuario,
        "username": usuario.username,
        "tipo": usuario.tipo,
        "esInstructor": usuario.tipo == "Instructor",
        "esAprendiz": usuario.tipo == "Aprendiz"
    }), 200