# Amigo Invisible · Drako

[▶ Ver el reel de 35 segundos en Instagram](https://www.instagram.com/p/Dgf_1hQuArv/)

Versión 0.1. Una web en español para organizar un único sorteo privado, con Python 3.10+ y SQLite. No requiere instalar paquetes. No pide acceso al correo ni envía mensajes.

- **Organización:** crea invitaciones individuales, comprueba quién activó su cuenta y lanza el sorteo. No se muestran asignaciones en su panel.
- **Participantes:** eligen contraseña desde una invitación de un solo uso, entran con su correo y ven las ideas de regalo del grupo. Cada cuenta solo ve su propio destinatario.
- **Sorteo:** al menos tres participantes activos; nadie se asigna a sí mismo y cada persona recibe un regalo. Una vez cerrado no se puede repetir desde la web.

## Probar con personajes ficticios

```bash
python3 demo.py
```

Abre `http://127.0.0.1:3000`. La demo trae un grupo ficticio y un sorteo ya realizado, que se recrean en cada arranque. Prueba con `alba@example.test` y `diego@example.test` (contraseña de demo: `solo-para-la-demo!`). El perfil organizador es `organizacion@example.test`.

## Probar desde cero en tu ordenador

```bash
python3 app.py crear-admin organizacion@example.test
python3 app.py demo-local
```

Abre `http://127.0.0.1:8765`. Elige una contraseña de al menos 12 caracteres al crear el admin. Crea y comparte cada invitación por un canal privado, añadiendo el origen de la web si el enlace mostrado es relativo. Para probar varias personas, usa perfiles distintos del navegador.

La cuenta de organización no participa en el sorteo. Si la persona organizadora quiere jugar, debe invitar también a una cuenta de participante con otro correo. Los enlaces caducan en 72 h. Las preferencias son visibles para los participantes activos. No adjuntes ni compartas el archivo SQLite: contiene los datos y las asignaciones del grupo. El sorteo es privado **dentro de la app**, no frente a quien administre el servidor o su base de datos.

## Pruebas y alcance

```bash
python3 -m unittest -v tests
```

Se prueba invitación y activación, control por roles, acceso y salida, preferencias, sorteo con destinatarios únicos y aislamiento de resultados por cuenta.

Los comandos de arriba arrancan **solo en localhost**. Para jugar desde varios dispositivos hace falta desplegar una instancia de uso real con HTTPS, un servidor WSGI de producción, almacenamiento persistente, backups privados y una cuenta organizadora que no sea de demo. `make_app(ruta_sqlite)` activa la cookie segura por defecto. No hay recuperación automática de contraseñas ni múltiples grupos en esta primera versión.
