from django.shortcuts import render, redirect
from django.http import HttpResponseNotFound, HttpResponseServerError
from django.contrib.auth.hashers import make_password
from django.contrib.auth.hashers import check_password
from django.db import connection, OperationalError
from django.db.models import Sum, Count
from django.contrib import messages
from django.db import transaction, IntegrityError
from .forms import PersonaForm, UsuarioForm
from .models import Album, Cancion, Genero, Empresa, Concierto, Pais, Persona, Usuario, Artista, Encargado, Reproduccion
import uuid
import logging

# ─────────────────────────────────────────────
# SISTEMA DE REGISTRO DE USUARIOS
# ─────────────────────────────────────────────
def registro_general_view(request):
    if request.method == 'POST':
        # El rol seleccionado en las tarjetas visuales (USUARIO, ARTISTA, ENCARGADO)
        rol = request.POST.get('tipo_rol') 

        # Capturamos los datos base de Identidad.Persona
        nombre = request.POST.get('nombre')[:50]
        apellido = request.POST.get('apellido')[:50]
        sexo = request.POST.get('sexo')
        fecha_nac = request.POST.get('fecha_nac')
        correo = request.POST.get('correo')[:75]
        password_raw = request.POST.get('password')

        # Encriptamos la contraseña para la BD
        hashed_pw = make_password(password_raw)

        # Manejo de Foto (Binario)
        foto_file = request.FILES.get('foto_perfil')
        foto_binary = foto_file.read() if foto_file else None

        try:
            if rol == 'USUARIO':
                username_val = request.POST.get('username')
                ciudad_val = request.POST.get('ciudad')
                pais_origen_val = request.POST.get('pais_origen')
                pais_residencia_val = request.POST.get('pais_residencia')

                sql = """
                    EXEC [Identidad].[SP_RegistrarOyente] 
                    @nombre=%s, @apellido=%s, @sexo=%s, @anioNacimiento=%s, 
                    @correo=%s, @contrasena=%s, @fotoPerfil=%s, 
                    @username=%s, @ciudad=%s, @paisOrigen=%s, @paisResidencia=%s
                """
                params = [nombre, apellido, sexo, fecha_nac, correo, hashed_pw, foto_binary, username_val, 
                          ciudad_val, pais_origen_val, pais_residencia_val]
                # Ejecutar SP
                _fetch(sql, params)

            elif rol == 'ARTISTA':
                username_val = request.POST.get('username')
                apodo_val = request.POST.get('apodo')
                tipo_artista_val = request.POST.get('tipo_artista')
                pais_origen_val = request.POST.get('pais_origen')
                pais_residencia_val = request.POST.get('pais_residencia')
                genero_val = request.POST.get('genero')
                discografica_val = request.POST.get('discografica')

                sql = """
                    EXEC [Identidad].[SP_RegistrarArtista] 
                    @nombre=%s, @apellido=%s, @sexo=%s, @anioNacimiento=%s, 
                    @correo=%s, @contrasena=%s, @fotoPerfil=%s, 
                    @username=%s, @apodo=%s, @tipoArtista=%s, @paisOrigen=%s, @paisResidencia=%s, 
                    @genero=%s, @discografica=%s
                """
                params = [nombre, apellido, sexo, fecha_nac, correo, hashed_pw, foto_binary, username_val, 
                          apodo_val, tipo_artista_val, pais_origen_val, pais_residencia_val, genero_val, discografica_val]
                # Ejecutar SP
                _fetch(sql, params)

            elif rol == 'ENCARGADO':
                telefono_val = request.POST.get('telefono')
                pais_sucursal_val = int(request.POST.get('pais_sucursal')) if request.POST.get('pais_sucursal') else None
                empresa_val = request.POST.get('empresa')

                sql = """
                    EXEC [Identidad].[SP_RegistrarEncargado] 
                    @nombre=%s, @apellido=%s, @sexo=%s, @anioNacimiento=%s, 
                    @correo=%s, @contrasena=%s, @fotoPerfil=%s, 
                    @telefono=%s, @paisSucursal=%s, @empresa=%s
                """
                params = [
                    nombre, apellido, sexo, fecha_nac, correo, 
                    hashed_pw, foto_binary, telefono_val, pais_sucursal_val, empresa_val]
                # Ejecutar SP
                _fetch(sql, params)
            
            messages.success(request, '¡Cuenta creada con éxito! Por favor inicia sesión.')
            return redirect('login')
        
        except Exception as e:
            messages.error(request, f"Error al registrar: {e}")

    # Petición GET: Mandamos los catálogos
    context = {
        'paises': Pais.objects.all(),
        'generos': Genero.objects.all(),
        'empresas': Empresa.objects.all(),
        # 'emociones': Emocion.objects.all(), # (Descomenta si ya agregaste Emocion)
    }
    return render(request, 'core/login.html', context)

# ─────────────────────────────────────────────
# CRUD ARTISTA: SUBIR SENCILLO
# ─────────────────────────────────────────────
def crear_album_view(request): 
    
    if request.session.get('rol') != 'ARTISTA':
        messages.error(request, 'Acceso denegado. Área exclusiva para Artistas.')
        return redirect('login')
    
    if request.method == 'POST':
        # 1. Datos del Álbum
        nombre_album = request.POST.get('titulo_album')[:50]
        desc_album = request.POST.get('descripcion_album')[:500]
        genero_val = request.POST.get('genero_album')
        discografica_val = request.POST.get('discografica')
        
        # Procesar Portada Binaria (Aplica tanto al álbum como a las canciones)
        cover_file = request.FILES.get('album_cover')
        cover_binary = cover_file.read() if cover_file else None

        # 2. Datos de las Pistas (Arreglos dinámicos del Step 2)
        track_titles = request.POST.getlist('track_titles[]')
        track_isrcs = request.POST.getlist('track_isrc[]')
        track_files = request.FILES.getlist('track_files[]')

        # 3. Lógica de Negocio (Duración en formato INT)
        # Por ahora asignamos 180 seg (3 min) a cada pista para satisfacer a SQL Server.
        duracion_por_pista = 180 
        duracion_total_album = len(track_titles) * duracion_por_pista

        try:
            with transaction.atomic():
                # A. Guardar el Álbum contenedor en la BD
                nuevo_album = Album(
                    nombreAlbum=nombre_album,
                    duracionAlbum=duracion_total_album, # Total int
                    descripcionAlbum=desc_album,
                    portadaAlbum=cover_binary,          # Binario
                    genero_id=genero_val,
                    discografica_id=discografica_val
                )
                nuevo_album.save()

                # B. Bucle para guardar cada Canción asociada al Álbum
                for i in range(len(track_titles)):
                    t_title = track_titles[i][:50]
                    # Si no escribió ISRC, generamos uno único
                    t_isrc = track_isrcs[i] if track_isrcs[i] else f"SYS-{uuid.uuid4().hex[:8].upper()}"
                    
                    # Convertimos el archivo MP3 a bytes
                    t_file_binary = track_files[i].read() if i < len(track_files) else None

                    nueva_cancion = Cancion(
                        ISRC_Cancion=t_isrc,
                        nombreCancion=t_title,
                        duracionCancion=duracion_por_pista,
                        fuenteCancion=t_file_binary,  # Archivo de audio Binario
                        portadaCancion=cover_binary,  # Hereda la portada del álbum
                        insignia_id=None,
                        album_id=nuevo_album.idAlbum,
                        album_discografica_ruc=discografica_val
                    )
                    nueva_cancion.save()

            messages.success(request, f'¡El álbum "{nombre_album}" con {len(track_titles)} pistas se publicó correctamente!')
            return redirect('artista_dashboard')

        except Exception as e:
            messages.error(request, f"Error al guardar en la Base de Datos: {e}")
            print(f"Error: {e}")

    # Si es GET, cargamos los datos del catálogo
    context = {
        'es_artista': True,
        'generos': Genero.objects.all(),
        'discograficas': Empresa.objects.all(),
    }
    return render(request, "core/crear_album.html", context)   


logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────
def _fetch(sql, params=()):
    """Run a raw SQL query safely and return rows as dicts."""
    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    except OperationalError as e:
        logger.error("DB error: %s", e)
        return []

def _fetch_multi(sql, params=()):
    """Ejecuta un SP que devuelve MÚLTIPLES result sets (tablas)."""
    resultados = []
    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            # El cursor de Django envuelve al de pyodbc, accedemos al interno
            inner_cursor = cur.cursor
            while True:
                if inner_cursor.description:
                    cols = [col[0] for col in inner_cursor.description]
                    filas = [dict(zip(cols, row)) for row in inner_cursor.fetchall()]
                    resultados.append(filas)
                else:
                    resultados.append([])
                
                # Avanzamos a la siguiente tabla (Result Set) devuelta por el SP
                if not inner_cursor.nextset():
                    break
    except Exception as e:
        logger.error("Error DB multi-fetch: %s", e)
    return resultados
# ─────────────────────────────────────────────
# SISTEMA DE SESIONES: LOGIN REAL
# ─────────────────────────────────────────────
def login_view(request):
    # Si el usuario ya tiene sesión, lo enviamos directo a su dashboard
    if 'usuario_id' in request.session:
        rol = request.session.get('rol')
        if rol == 'ARTISTA': return redirect('artista_dashboard')
        elif rol == 'ENCARGADO': return redirect('admin_eventos')
        else: return redirect('oyente_dashboard')

    if request.method == 'POST':
        correo = request.POST.get('correo')
        password = request.POST.get('password')

        try:
            # Llamada al SP
            sql = "EXEC [Identidad].[SP_ValidarLogin] @correo = %s"
            resultado = _fetch(sql, [correo])
            
            if resultado:
                user_data = resultado[0]
                # user_data tendrá: idPersona, contrasenaPersona, tipoPersona, nombrePersona
                
                if check_password(password, user_data['contrasenaPersona']):
                    request.session['usuario_id'] = user_data['idPersona']
                    request.session['rol'] = user_data['tipoPersona']
                    request.session['nombre'] = user_data['nombrePersona']

                messages.success(request, f'¡Bienvenido de vuelta, {user_data.nombrePersona}!')
                if user_data.tipoPersona == 'ARTISTA':
                    return redirect('artista_dashboard')
                elif user_data.tipoPersona == 'ENCARGADO':
                    return redirect('admin_eventos')
                else:
                    return redirect('oyente_dashboard')
            else:
                messages.error(request, 'Credenciales incorrectas. Intenta de nuevo.')
                
        except Persona.DoesNotExist:
            messages.error(request, 'No existe una cuenta asociada a este correo.')

    context = {
        'paises': Pais.objects.all(),
        'generos': Genero.objects.all(),
        'empresas': Empresa.objects.all(),
    }
    return render(request, 'core/login.html', context)

# Vista para cerrar sesión
def logout_view(request):
    request.session.flush() # Destruye todas las variables de sesión y la cookie
    messages.info(request, 'Has cerrado sesión correctamente.')
    return redirect('login')

# ─────────────────────────────────────────────
# OYENTE
# ─────────────────────────────────────────────
def oyente_dashboard_view(request):
    if request.session.get('rol') != 'USUARIO':
        return redirect('login')

    usuario_id = request.session.get('usuario_id')
    nombre_usuario = request.session.get('nombre', 'Oyente')

    # Ejecutamos el SP que trae todo de golpe
    rs = _fetch_multi("EXEC [Actividad].[SP_GetDashboardOyente] %s", [usuario_id])
    
    # Asignación segura de los 4 Result Sets
    stats_data = rs[0][0] if len(rs) > 0 and rs[0] else {"canciones_totales": 0, "horas_totales": 0}
    historial = rs[1] if len(rs) > 1 else []
    tendencias = rs[2] if len(rs) > 2 else []
    artistas = rs[3] if len(rs) > 3 else []

    stats = {
        "horas": round(stats_data.get('horas_totales', 0) or 0, 1),
        "canciones": stats_data.get('canciones_totales', 0),
        "racha": 0 
    }

    context = {
        "nombre_usuario": nombre_usuario,
        "historial": historial,
        "stats": stats,
        "artistas": artistas,
        "tendencias": tendencias
    }
    return render(request, "core/oyente_dashboard.html", context)

def explorar_view(request):
    usuario_id = request.session.get('usuario_id', 0)
    rs = _fetch_multi("EXEC [Actividad].[SP_GetExplorarContenido] %s", [usuario_id])
    
    context = {
        "canciones": rs[0] if len(rs) > 0 else [],
        "albumes_relacionados": rs[1] if len(rs) > 1 else [],
    }
    return render(request, "core/explorar.html", context)

def eventos_view(request):
    eventos_db = _fetch("EXEC [Eventos].[SP_GetConciertosActivos]")
    return render(request, "core/eventos.html", {"eventos": eventos_db})

def gamificacion_view(request):
    usuario_id = request.session.get('usuario_id', 0)
    rs = _fetch_multi("EXEC [Gamificacion].[SP_GetProgresoGamificacion] %s", [usuario_id])
    
    progreso = rs[0][0] if len(rs) > 0 and rs[0] else {"total_escuchadas": 0, "nivel_actual": "Novato"}
    insignias = rs[1] if len(rs) > 1 else []

    context = {
        "progreso": progreso,
        "insignias": insignias,
    }
    return render(request, "core/gamificacion.html", context)

def biblioteca_view(request):
    usuario_id = request.session.get('usuario_id', 0)
    rs = _fetch_multi("EXEC [Actividad].[SP_GetBibliotecaUsuario] %s", [usuario_id])
    
    context = {
        "me_gusta": rs[0] if len(rs) > 0 else [],
        "playlists": rs[1] if len(rs) > 1 else [],
    }
    return render(request, "core/biblioteca.html", context)

# ─────────────────────────────────────────────
# DETALLE (Álbum / Artista / Playlist)
# ─────────────────────────────────────────────
def artista_view(request, artista_id):
    rs = _fetch_multi("EXEC [Identidad].[SP_GetPerfilArtista] %s", [artista_id])
    
    context = {
        "artista": rs[0][0] if len(rs) > 0 and rs[0] else None,
        "albumes": rs[1] if len(rs) > 1 else [],
        "canciones_populares": rs[2] if len(rs) > 2 else [],
    }
    return render(request, "core/artista.html", context)

def album_view(request, album_id, ruc_empresa):
    rs = _fetch_multi("EXEC [Musica].[SP_GetDetalleAlbum] %s, %s", [album_id, ruc_empresa])
    
    context = {
        "album": rs[0][0] if len(rs) > 0 and rs[0] else None,
        "canciones": rs[1] if len(rs) > 1 else [],
    }
    return render(request, "core/album.html", context)

def playlist_view(request, playlist_id):
    rs = _fetch_multi("EXEC [Actividad].[SP_GetDetallePlaylist] %s", [playlist_id])
    
    context = {
        "playlist": rs[0][0] if len(rs) > 0 and rs[0] else None,
        "canciones": rs[1] if len(rs) > 1 else [],
    }
    return render(request, "core/playlist.html", context)

# ─────────────────────────────────────────────
# ARTISTA (panel)
# ─────────────────────────────────────────────
import datetime

def artista_dashboard_view(request):
    if request.session.get('rol') != 'ARTISTA':
        return redirect('login')

    artista_id = request.session.get('usuario_id')
    rs = _fetch_multi("EXEC [Actividad].[SP_GetDashboardArtista] %s", [artista_id])

    context = {
        "es_artista": True,
        "estadisticas": rs[0][0] if len(rs) > 0 and rs[0] else {"total_streams": 0, "total_horas": 0},
        "top_canciones": rs[1] if len(rs) > 1 else [],
    }
    return render(request, "core/artista_dashboard.html", context)

def subir_sencillo_view(request):
    if request.session.get('rol') != 'ARTISTA':
        return redirect('login')

    if request.method == 'POST':
        artista_id = request.session.get('usuario_id')
        titulo = request.POST.get('titulo_cancion')[:50]
        isrc = request.POST.get('isrc') or f"SYS-{uuid.uuid4().hex[:8].upper()}"
        duracion = 180
        letra = request.POST.get('letra')
        album_id = request.POST.get('album_id') # Debes capturarlo del formulario HTML
        ruc_empresa = request.POST.get('discografica')
        
        audio_file = request.FILES.get('audio_file')
        cover_file = request.FILES.get('single_cover')
        audio_binary = audio_file.read() if audio_file else None
        cover_binary = cover_file.read() if cover_file else None
        
        try:
            sql = """
                EXEC [Musica].[SP_InsertarSencillo]
                @isrc=%s, @nombre=%s, @duracion=%s, @letra=%s, @fuente=%s, 
                @portada=%s, @album_id=%s, @ruc_empresa=%s, @artista_id=%s
            """
            params = [isrc, titulo, duracion, letra, audio_binary, cover_binary, album_id, ruc_empresa, artista_id]
            _fetch(sql, params)

            messages.success(request, 'Sencillo publicado exitosamente.')
            return redirect('artista_dashboard')
        except Exception as e:
            messages.error(request, f"Error BD: {e}")

    context = {
        'es_artista': True,
        'albumes': Album.objects.all(), # Mandar catálogo para asociar el sencillo
        'discograficas': Empresa.objects.all(),
    }
    return render(request, "core/subir_sencillo.html", context)

def regalias_view(request):
    if request.session.get('rol') != 'ARTISTA':
        return redirect('login')

    artista_id = request.session.get('usuario_id')
    now = datetime.datetime.now()
    
    rs = _fetch("EXEC [Negocio].[SP_CalcularRegalias] %s, %s, %s", [artista_id, now.month, now.year])
    
    context = {
        "es_artista": True,
        "resumen": rs[0] if rs else {"TotalReproducciones": 0, "IngresoBruto": 0, "ComisionDiscografica": 0, "IngresoNetoArtista": 0},
        "mes_actual": f"{now.month}/{now.year}"
    }
    return render(request, "core/regalias.html", context)

# ─────────────────────────────────────────────
# ADMINISTRADOR
# ─────────────────────────────────────────────
def admin_dashboard_view(request):
    if request.session.get('rol') != 'ENCARGADO':
        messages.error(request, 'Acceso denegado. Privilegios de Encargado requeridos.')
        return redirect('login')

    # Paso 1: KPIs reales
    usuarios_totales = Usuario.objects.count()
    # Contamos cuántos usuarios únicos han escuchado música hoy/recientemente
    sql_activos = "SELECT COUNT(DISTINCT Usuario_idPersona) AS activos FROM Actividad.Reproduccion"
    usuarios_activos_hoy = _fetch(sql_activos, [])[0]['activos'] if _fetch(sql_activos, []) else 0

    # Paso 2 y 3: Listas agrupadas usando ORM y sin fallbacks
    artistas_top = Artista.objects.select_related('persona').all()[:5]
    
    canciones_top = Cancion.objects.annotate(
        plays=Count('reproduccion')
    ).order_by('-plays')[:5]

    albumes_top = Album.objects.annotate(
        tracks=Count('canciones')
    ).order_by('-tracks')[:4]

    generos_top = Genero.objects.annotate(
        album_count=Count('album')
    ).order_by('-album_count')[:4]

    eventos_top = Concierto.objects.order_by('-aforoConcierto')[:3]

    context = {
        "es_admin": True,
        "usuarios_totales": usuarios_totales,
        "usuarios_activos_hoy": usuarios_activos_hoy,
        "nuevos_registros_mes": usuarios_totales, # Igual al total por ahora
        "artistas_top": artistas_top,
        "canciones_top": canciones_top,
        "generos_top": generos_top,
        "eventos_top": eventos_top,
        "albumes_top": albumes_top,
    }
    return render(request, "core/admin_dashboard.html", context)

def administrar_usuarios_view(request):
    if request.session.get('rol') != 'ENCARGADO':
        return redirect('login')

    # Consulta real con cruce de tablas
    sql = """
        SELECT 
            u.idPersona as id,
            u.usernameUsuario as username,
            p.correoPersona as correo,
            p.nombrePersona + ' ' + ISNULL(p.apellidoPersona, '') as nombre_completo,
            ISNULL(u.estadoSuscripcion, 'Inactivo') as estado,
            pa.nombrePais as pais,
            ISNULL(s.tipoSuscripcion, 'Free') as plan_type
        FROM Identidad.Usuario u
        INNER JOIN Identidad.Persona p ON u.idPersona = p.idPersona
        LEFT JOIN Identidad.Pais pa ON u.paisResidenciaUsuario = pa.idPais
        LEFT JOIN Negocio.Suscripcion s ON u.Suscripcion_idSuscripcion = s.idSuscripcion
    """
    users_db = _fetch(sql, [])

    # Paso Único: Fallback eliminado. Si la BD falla o está vacía, manda una lista vacía [].
    context = {
        "es_admin": True,
        "usuarios": users_db
    }
    return render(request, "core/admin_usuarios.html", context)

def admin_eventos_view(request):
    eventos_db = _fetch(
        """SELECT
               c.idConcierto AS id,
               c.nombreConcierto AS nombre,
               CONVERT(VARCHAR(10), c.fechaConcierto, 103) AS fecha,
               c.ciudadConcierto + \', \' + p.nombrePais AS lugar,
               c.aforoConcierto AS aforo,
               \'Publicado\' AS estado
           FROM Eventos.Concierto c
           INNER JOIN Identidad.Pais p ON p.idPais = c.Pais_idPais"""
    )
    context = {
        "es_admin": True,
        "eventos": eventos_db or [],
    }
    return render(request, "core/admin_eventos.html", context)

def admin_insignias_view(request):
    badges_db = _fetch(
        """SELECT idInsignia, nombreInsignia AS nombre, detalleInsignia AS descripcion
           FROM Gamificacion.Insignia"""
    )
    context = {
        "es_admin": True,
        "insignias": badges_db or [],
    }
    return render(request, "core/admin_insignias.html", context)

# ─────────────────────────────────────────────
# OTRAS VISTAS (Perfil, Ajustes, Suscripción)
# ─────────────────────────────────────────────
def perfil_view(request):
    usuario_id = request.session.get('usuario_id')
    rs = _fetch("EXEC [Identidad].[SP_GetDetallePerfil] %s", [usuario_id])
    
    context = {
        "perfil": rs[0] if rs else None
    }
    return render(request, "core/perfil.html", context)

def suscripcion_view(request):
    usuario_id = request.session.get('usuario_id')
    rs = _fetch("EXEC [Negocio].[SP_GetEstadoSuscripcion] %s", [usuario_id])
    
    context = {
        "suscripcion": rs[0] if rs else None
    }
    return render(request, "core/suscripcion.html", context)

def ajustes_view(request):
    return render(request, "core/ajustes.html")


# ─────────────────────────────────────────────
# CRUD ENCARGADO: CREAR CONCIERTO
# ─────────────────────────────────────────────
def crear_concierto_view(request):
    if request.session.get('rol') != 'ENCARGADO':
        messages.error(request, 'Acceso denegado. Privilegios de Encargado requeridos.')
        return redirect('login')

    if request.method == 'POST':
        # Capturamos y limitamos los caracteres según la BD física
        nombre = request.POST.get('nombre_concierto')[:25]
        desc = request.POST.get('descripcion_concierto')[:500]
        aforo = request.POST.get('aforo')
        fecha = request.POST.get('fecha_concierto') # Formato: YYYY-MM-DDTHH:MM
        ciudad = request.POST.get('ciudad')[:25]
        pais_val = request.POST.get('pais')
        discografica_val = request.POST.get('discografica')

        try:
            with transaction.atomic():
                nuevo_concierto = Concierto(
                    nombreConcierto=nombre,
                    descripcionConcierto=desc,
                    aforoConcierto=aforo,
                    fechaConcierto=fecha,
                    ciudadConcierto=ciudad,
                    discografica_ruc=discografica_val,
                    pais_id=pais_val
                )
                nuevo_concierto.save()

            messages.success(request, f'Concierto "{nombre}" programado exitosamente.')
            # Redirigir al panel de administración de eventos
            return redirect('admin_eventos') 
        except Exception as e:
            messages.error(request, f"Error al guardar en la BD: {e}")
            print(f"Error Concierto: {e}")

    # Petición GET: Enviamos los catálogos para los menús desplegables
    context = {
        'paises': Pais.objects.all(),
        'discograficas': Empresa.objects.all(),
    }
    return render(request, "core/crear_concierto.html", context)

# ─────────────────────────────────────────────
# MANEJO DE ERRORES
# ─────────────────────────────────────────────
def error_404_view(request, exception=None):
    context = {
        "error_code":    "404",
        "error_message": "Página no encontrada",
    }
    return render(request, "core/error.html", context, status=404)

def error_500_view(request):
    context = {
        "error_code":    "500",
        "error_message": "Error interno del servidor",
    }
    return render(request, "core/error.html", context, status=500)

def error_403_view(request, exception=None):
    context = {
        "error_code":    "403",
        "error_message": "Acceso denegado",
    }
    return render(request, "core/error.html", context, status=403)

def error_400_view(request, exception=None):
    context = {
        "error_code":    "400",
        "error_message": "Solicitud incorrecta",
    }
    return render(request, "core/error.html", context, status=400)
