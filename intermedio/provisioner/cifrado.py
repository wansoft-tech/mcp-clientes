"""La clave de API de las bases del equipo, guardada cifrada en Odoo.

Odoo cifra con la clave pública del intermedio y guarda solo el texto cifrado:
nadie la puede leer desde Odoo, ni un administrador, ni un backup, ni la copia
de staging. Solo el intermedio, que tiene la clave privada, la descifra, cuando
Odoo le pide crear o actualizar un servidor sin volver a cargarla.

Lo cifrado lleva, además de la clave, el origen (la dirección del Odoo) y el
número de la línea. El intermedio solo lo usa si coinciden con quien lo manda
y con la línea que pide: una copia de staging no puede usar el texto cifrado de
producción para levantar un servidor contra la base de un cliente.

RSA-OAEP con SHA-256. La clave privada vive en CLAVE_PRIVADA_B64, en las
variables del propio intermedio en Easypanel: el PEM completo en base64, en una
sola línea. Si no está, el intermedio la genera la primera vez que Odoo la
necesita y la guarda él mismo ahí: no hay que hacer nada a mano.
"""
import base64
import json

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_RELLENO = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def cargar(texto_b64):
    """La clave privada, o None si no está configurada."""
    if not (texto_b64 or '').strip():
        return None
    pem = base64.b64decode(texto_b64.strip())
    return serialization.load_pem_private_key(pem, password=None)


def generar():
    """Una clave privada nueva y su texto para CLAVE_PRIVADA_B64."""
    privada = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pem = privada.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    return privada, base64.b64encode(pem).decode()


def publica_pem(privada):
    return privada.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def cifrar(publica_pem_texto, api_key, origen, base_id):
    """Lo mismo que hace Odoo. Está acá para los tests."""
    publica = serialization.load_pem_public_key(publica_pem_texto.encode())
    datos = json.dumps({'v': 1, 'k': api_key, 'o': origen.rstrip('/'), 'b': int(base_id)}).encode()
    return base64.urlsafe_b64encode(publica.encrypt(datos, _RELLENO)).decode()


def descifrar(privada, texto, origen, base_id):
    """La clave de API, si lo cifrado es para este origen y esta línea."""
    try:
        datos = json.loads(privada.decrypt(base64.urlsafe_b64decode(texto.encode()), _RELLENO))
    except Exception:
        raise ValueError('La clave de API guardada no se puede descifrar con la clave de este intermedio.') from None
    if datos.get('o') != origen.rstrip('/') or int(datos.get('b', -1)) != int(base_id):
        raise ValueError('La clave de API guardada es de otro Odoo o de otra línea.')
    if not datos.get('k'):
        raise ValueError('La clave de API guardada está vacía.')
    return datos['k']
