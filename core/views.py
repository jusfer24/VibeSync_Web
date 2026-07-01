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
        # 1. Capturamos los datos base de Identidad.Persona
        nombre = request.POST.get('nombre')[:50]
        apellido = request.POST.get('apellido')[:50]
        sexo = request.POST.get('sexo')
        fecha_nac = request.POST.get('fecha_nac')
        correo = request.POST.get('correo')[:75]
        password_raw = request.POST.get('password')
        
        # El rol seleccionado en las tarjetas visuales (USUARIO, ARTISTA, ENCARGADO)
        rol = request.POST.get('tipo_rol') 

        try:
            with transaction.atomic():
                # 2. Creamos el Supertipo (Persona)
                nueva_persona = Persona(
                    nombrePersona=nombre,
                    apellidoPersona=apellido,
                    sexoPersona=sexo,
                    anioNacimientoPersona=fecha_nac,
                    correoPersona=correo,
                    tipoPersona=rol,
                    contrasenaPersona=make_password(password_raw) # 🔐 Seguridad real
                )
                nueva_persona.save() # Se genera el idPersona

                # 3. Creamos el Subtipo según la elección
                if rol == 'USUARIO':
                    Usuario.objects.create(
                        persona=nueva_persona, # Llave OneToOne
                        usernameUsuario=request.POST.get('username')[:75],
                        ciudadUsuario=request.POST.get('ciudad')[:50],
                        paisOrigen_id=request.POST.get('pais_origen'),
                        paisResidencia_id=request.POST.get('pais_residencia'),
                        genero_id=request.POST.get('genero_fav'),
                        estadoSuscripcion='Activo', # Valor por defecto inicial
                        metodoPago=None,
                        suscripcion_id=1 # Asumiendo 1 = Freemium
                    )
                
                elif rol == 'ARTISTA':
                    Artista.objects.create(
                        persona=nueva_persona,
                        usernameArtista=request.POST.get('username')[:75],
                        apodoArtista=request.POST.get('apodo')[:20],
                        tipoArtista=request.POST.get('tipo_artista')[:25],
                        paisOrigen_id=request.POST.get('pais_origen'),
                        paisResidencia_id=request.POST.get('pais_residencia'),
                        genero_id=request.POST.get('genero_fav'),
                        discografica_id=request.POST.get('discografica')
                    )

                elif rol == 'ENCARGADO':
                    Encargado.objects.create(
                        persona=nueva_persona,
                        telfEncargado=request.POST.get('telefono')[:10],
                        paisSucursal_id=request.POST.get('pais_sucursal'),
                        pais_id=request.POST.get('pais_sucursal'), # Llave referencial general
                        empresa_id=request.POST.get('empresa')
                    )

            messages.success(request, '¡Cuenta creada con éxito! Por favor inicia sesión.')
            return redirect('login')

        except Exception as e:
            messages.error(request, f"Error al registrar cuenta: {e}")
            print(f"Error Registro: {e}")

    # Petición GET: Mandamos los catálogos
    context = {
        'paises': Pais.objects.all(),
        'generos': Genero.objects.all(),
        'empresas': Empresa.objects.all(),
        # 'emociones': Emocion.objects.all(), # (Descomenta si ya agregaste Emocion)
    }
    return render(request, 'core/login.html', context)

# ─────────────────────────────────────────────
# CREACIÓN DE CUENTAS (CRUD - CREATE)
# ─────────────────────────────────────────────
def registro_oyente_view(request):
    if request.method == 'POST':
        # Instanciamos ambos formularios con los datos que envió el usuario
        form_persona = PersonaForm(request.POST)
        form_usuario = UsuarioForm(request.POST)

        if form_persona.is_valid() and form_usuario.is_valid():
            try:
                # Abrimos el bloque transaccional atómico
                with transaction.atomic():
                    # 1. Guardamos la Persona primero para que SQL Server genere el idPersona
                    persona = form_persona.save(commit=False)
                    persona.tipoPersona = 'USUARIO'
                    
                    # NUEVO: Encriptamos la contraseña antes de mandarla a SQL Server
                    raw_password = form_persona.cleaned_data['contrasenaPersona']
                    persona.contrasenaPersona = make_password(raw_password)
                    
                    persona.save()

                messages.success(request, '¡Cuenta de Oyente creada con éxito!')
                return redirect('login') # Redirigimos al login tras el éxito

            except IntegrityError as e:
                # Si algo falla a nivel de base de datos (ej. un constraint no cumplido),
                # la transacción se revierte completa.
                messages.error(request, 'Error en la base de datos al crear la cuenta.')
                print(f"Error de Integridad: {e}")
        else:
            messages.error(request, 'Por favor, corrige los errores del formulario.')
    else:
        # Petición GET: Mostramos los formularios vacíos
        form_persona = PersonaForm(initial={'tipoPersona': 'USUARIO'})
        form_usuario = UsuarioForm()

    context = {
        'form_persona': form_persona,
        'form_usuario': form_usuario,
        'accion': 'Registrar',
    }
    # Reutilizamos tu template existente
    return render(request, 'core/usuario_form.html', context)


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

def subir_sencillo_view(request):
    if request.session.get('rol') != 'ARTISTA':
        messages.error(request, 'Acceso denegado. Área exclusiva para Artistas.')
        return redirect('login')

    if request.method == 'POST':
        titulo = request.POST.get('titulo_cancion')[:50] # Límite de 50 chars según tu BD
        genero_val = request.POST.get('genero_cancion')
        discografica_val = request.POST.get('discografica')
        isrc = request.POST.get('isrc') or f"SYS-{uuid.uuid4().hex[:8].upper()}"
        letra = request.POST.get('letra')
        
        # 1. CAPTURA Y CONVERSIÓN A BINARIO
        audio_file = request.FILES.get('audio_file')
        cover_file = request.FILES.get('single_cover')
        
        audio_binary = audio_file.read() if audio_file else None
        cover_binary = cover_file.read() if cover_file else None
        
        # Duración simulada en segundos (INT)
        duracion_segundos = 180 

        try:
            with transaction.atomic():
                # Crear Álbum
                nuevo_album = Album(
                    nombreAlbum=f"{titulo} (Single)"[:50],
                    duracionAlbum=duracion_segundos,
                    descripcionAlbum="Sencillo oficial",
                    portadaAlbum=cover_binary, # Inserción Binaria
                    genero_id=genero_val,
                    discografica_id=discografica_val
                )
                nuevo_album.save()

                # Crear Canción
                nueva_cancion = Cancion(
                    ISRC_Cancion=isrc,
                    nombreCancion=titulo,
                    duracionCancion=duracion_segundos,
                    letraCancion=letra,
                    fuenteCancion=audio_binary, # Inserción Binaria del MP3
                    portadaCancion=cover_binary, # Inserción Binaria
                    insignia_id=None, # Nullable por defecto
                    album_id=nuevo_album.idAlbum,
                    album_discografica_ruc=discografica_val
                )
                nueva_cancion.save()

            messages.success(request, 'Sencillo publicado (Audio y Portada guardados en BD).')
            return redirect('artista_dashboard')
        except Exception as e:
            messages.error(request, f"Error BD: {e}")
            print(e)

    context = {
        'es_artista': True,
        'generos': Genero.objects.all(),
        'discograficas': Empresa.objects.all(),
    }
    return render(request, "core/subir_sencillo.html", context)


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

def _get_artistas_locales(pais_id=1, limit=8):
    sql = """
            SELECT TOP (%s)
                a.apodoArtista, a.tipoArtista,
                p.nombrePersona + ' ' + p.apellidoPersona AS nombreCompleto
            FROM Identidad.Artista a
            INNER JOIN Identidad.Persona p ON a.idPersona = p.idPersona
            WHERE a.paisResidencia = %s
        """
        
        # Pasamos los parámetros en una lista, respetando el orden
    params = [limit, pais_id]
        
        # Esto llamará a _fetch con la sintaxis correcta que el driver sí sabe interpretar
    return _fetch(sql, params)

def _get_tendencias(limit=6):
    # Django hace el LEFT JOIN, el GROUP BY y el ORDER BY automáticamente por debajo
    tendencias = Cancion.objects.annotate(
        total_plays=Count('reproduccion') # Relación inversa generada por el ForeignKey
    ).order_by('-total_plays')[:limit]
    
    # Retornamos la lista de diccionarios para que el HTML la lea sin problemas
    return [{'nombre': c.nombreCancion, 'total_plays': c.total_plays} for c in tendencias]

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
            # 1. Buscamos a la persona en la BD por su correo
            persona = Persona.objects.get(correoPersona=correo)
            
            # 2. Comparamos la contraseña desencriptando el Hash
            if check_password(password, persona.contrasenaPersona):
                
                # 3. ¡ÉXITO! Inyectamos las credenciales en la cookie de sesión
                request.session['usuario_id'] = persona.idPersona
                request.session['rol'] = persona.tipoPersona
                request.session['nombre'] = persona.nombrePersona
                
                # 4. Enrutamiento inteligente por Rol
                messages.success(request, f'¡Bienvenido de vuelta, {persona.nombrePersona}!')
                if persona.tipoPersona == 'ARTISTA':
                    return redirect('artista_dashboard')
                elif persona.tipoPersona == 'ENCARGADO':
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
    # Paso 4: Usar 'nombre' de la sesión real
    nombre_usuario = request.session.get('nombre', 'Oyente')

    # Paso 1: Consultar país real del usuario
    try:
        usuario = Usuario.objects.select_related('paisResidencia').get(pk=usuario_id)
        pais_usuario = usuario.paisResidencia.nombrePais
    except Usuario.DoesNotExist:
        pais_usuario = "No definido"

    # Paso 2: Calcular estadísticas reales de reproducción
    sql_stats = """
        SELECT 
            COUNT(r.idReproduccion) AS canciones,
            ISNULL(SUM(c.duracionCancion), 0) / 3600.0 AS horas
        FROM Actividad.Reproduccion r
        INNER JOIN Musica.Cancion c ON r.Cancion_ISRC_Cancion = c.ISRC_Cancion
        WHERE r.Usuario_idPersona = %s
    """
    # Se mantiene la lista con el parámetro
    stats_data = _fetch(sql_stats, [usuario_id])
    stats = {
        "horas": round(stats_data[0]['horas'], 1) if stats_data else 0,
        "canciones": stats_data[0]['canciones'] if stats_data else 0,
        "racha": 0 
    }

    # Paso 3: Historial real de las últimas reproducciones
    sql_hist = """
        SELECT TOP (5) c.nombreCancion as titulo, a.nombreAlbum as artista_o_album
        FROM Actividad.Reproduccion r
        INNER JOIN Musica.Cancion c ON r.Cancion_ISRC_Cancion = c.ISRC_Cancion
        LEFT JOIN Musica.Album a ON c.Album_idAlbum = a.idAlbum
        WHERE r.Usuario_idPersona = %s
        ORDER BY r.idReproduccion DESC
    """
    historial = _fetch(sql_hist, [usuario_id])

    context = {
        "nombre_usuario": nombre_usuario,
        "pais_usuario": pais_usuario,
        "historial": historial,
        "stats": stats,
        "artistas": _get_artistas_locales(),
        "tendencias": _get_tendencias()
    }
    return render(request, "core/oyente_dashboard.html", context)

def explorar_view(request):
    q = request.GET.get("q", "").strip()
    context = {
        "historial_busquedas": [
            {"tipo_ui": "cancion", "titulo": "Synthwave Andino Mix",
             "subtitulo": "Canción · VibeSync", "inicial": "S", "color": "0d1422"},
            {"tipo_ui": "artista", "titulo": "Guardarraya",
             "subtitulo": "Artista",            "inicial": "G", "color": "0d2210"},
            {"tipo_ui": "album",   "titulo": "Noches de Quito",
             "subtitulo": "Álbum",              "inicial": "N", "color": "1c1000"},
        ],
        "resultado_principal": {
            "titulo": q or "VibeSync", "tipo": "Canción",
            "subtitulo": "Artista Local · Álbum VibeSync",
        },
        "canciones": [
            {"titulo": f"{q} (Remix)"   if q else "Remix",    "artista": "Artista", "duracion": "3:45"},
            {"titulo": f"{q} (Acústico)"if q else "Acústico", "artista": "Artista", "duracion": "4:10"},
        ],
        "albumes_relacionados": [
            {"titulo": "El Primer Disco", "tipo": "Álbum"},
            {"titulo": "Lados B",         "tipo": "EP"},
        ],
        "artistas_genero": [
            {"nombre": "La Máquina Camaleón", "tipo": "Artista"},
            {"nombre": "Guardarraya",         "tipo": "Artista"},
        ],
    }
    return render(request, "core/explorar.html", context)

def gamificacion_view(request):
    context = {
        "progreso": {"nivel": 12, "xp_faltante": 350,
                     "porcentaje": 65, "xp_total": "12,400"},
        "insignias": [
            {"icono": "🎧", "nombre": "Primer Play",
             "descripcion": "Reprodujiste tu primera canción.", "obtenida": True, "fecha": "Hace 45 días"},
            {"icono": "🌙", "nombre": "Noctámbulo",
             "descripcion": "Escuchaste +10 canciones nocturnas.", "obtenida": True, "fecha": "Hace 12 días"},
            {"icono": "🏔️", "nombre": "Explorador Andino",
             "descripcion": "Descubriste 5 artistas ecuatorianos.", "obtenida": True, "fecha": "Hace 5 días"},
            {"icono": "🎭", "nombre": "Mood Master",
             "descripcion": "Registra 5 estados de ánimo distintos.", "obtenida": False},
            {"icono": "⭐", "nombre": "Fan Destacado",
             "descripcion": "Escucha un álbum +20 veces.", "obtenida": False},
            {"icono": "🔥", "nombre": "En Llamas",
             "descripcion": "Escucha música 7 días seguidos.", "obtenida": False},
        ],
    }
    return render(request, "core/gamificacion.html", context)

def biblioteca_view(request):
    context = {
        "me_gusta": {
            "canciones": [{"titulo": "Crimen Perfecto", "artista": "Guardarraya"}],
            "albumes":   [{"titulo": "Signos",          "artista": "Guardarraya"}],
            "artistas":  [{"nombre": "Guardarraya",     "genero": "Rock Andino"}],
        },
        "albums_alfabetico": [
            {"titulo": "Noches de Quito", "artista": "Guardarraya"},
            {"titulo": "Ecos del Cotopaxi", "artista": "MatS"},
        ],
        "playlists_alfabetico": [
            {"nombre": "Vibra Local 🇪🇨", "total_canciones": 45},
            {"nombre": "Clásicos del Rock", "total_canciones": 42},
        ],
    }
    return render(request, "core/biblioteca.html", context)

def eventos_view(request):
    return render(request, "core/eventos.html", {"eventos": []})

# ─────────────────────────────────────────────
# DETALLE (Álbum / Artista / Playlist)
# ─────────────────────────────────────────────
def artista_view(request):
    context = {
        "artista": {
            "nombre": "La Máquina Camaleón",
            "oyentes_mensuales": "145,892",
            "color_hero": "linear-gradient(135deg,#2c3e50,#0d1422)",
            "imagen": "https://placehold.co/400x400/2c3e50/ffffff?text=LMC",
            "biografia": "Un proyecto sonoro nacido entre los páramos andinos.",
        },
        "canciones_populares": [
            {"numero": 1, "titulo": "El Gran Retorno",
             "reproducciones": "1,204,500", "duracion": "3:45"},
            {"numero": 2, "titulo": "Amarilla",
             "reproducciones": "985,200",   "duracion": "4:10"},
        ],
        "albumes": [
            {"titulo": "Amarilla",  "anio": "2017", "color": "f5a623"},
            {"titulo": "Camaleón",  "anio": "2020", "color": "2c3e50"},
        ],
    }
    return render(request, "core/artista.html", context)

def album_view(request):
    context = {
        "album": {
            "titulo": "Noches de Quito",
            "artista": "Guardarraya",
            "anio": "2023",
            "total_canciones": 8,
            "duracion_total": "32 min",
            "color_hero": "linear-gradient(135deg,#8e44ad,#0d1422)",
            "imagen": "https://placehold.co/400x400/8e44ad/ffffff?text=NDQ",
            "discografica": "Quito Play Music S.A.",
        },
        "canciones": [
            {"numero": 1, "titulo": "1537",          "artistas": "Guardarraya",            "duracion": "4:05"},
            {"numero": 2, "titulo": "Volcán",        "artistas": "Guardarraya",            "duracion": "3:50"},
            {"numero": 3, "titulo": "Cotopaxi",      "artistas": "Guardarraya",            "duracion": "5:12"},
            {"numero": 4, "titulo": "Tungurahua",    "artistas": "Guardarraya ft. ValeCruz","duracion": "3:33"},
            {"numero": 5, "titulo": "Quito de Noche","artistas": "Guardarraya",            "duracion": "4:28"},
            {"numero": 6, "titulo": "Mitad del Mundo","artistas": "Guardarraya",           "duracion": "3:45"},
            {"numero": 7, "titulo": "La Sequía",     "artistas": "Guardarraya",            "duracion": "4:58"},
            {"numero": 8, "titulo": "Fin de Ciclo",  "artistas": "Guardarraya",            "duracion": "6:02"},
        ],
    }
    return render(request, "core/album.html", context)

def playlist_view(request):
    context = {
        "playlist": {
            "nombre": "Vibra Local 🇪🇨",
            "creador": "VibeSync",
            "descripcion": "Lo mejor del talento ecuatoriano, curado por VibeSync.",
            "likes": "4,500",
            "total_canciones": 5,
            "color_hero": "linear-gradient(135deg,#16a085,#0d1422)",
            "imagen": "https://placehold.co/400x400/0d0d20/a855f7?text=⚡",
        },
        "canciones": [
            {"numero": 1, "titulo": "Crimen Perfecto",
             "album": "Signos",          "fecha_agregada": "Hace 2 días",   "duracion": "3:15"},
            {"numero": 2, "titulo": "1537",
             "album": "Noches de Quito", "fecha_agregada": "Hace 5 días",   "duracion": "4:05"},
            {"numero": 3, "titulo": "Amanecer Neón",
             "album": "Sintético",       "fecha_agregada": "Hace 1 semana", "duracion": "3:52"},
            {"numero": 4, "titulo": "El Gran Retorno",
             "album": "Camaleón",        "fecha_agregada": "Hace 2 semanas","duracion": "3:45"},
            {"numero": 5, "titulo": "Volcán",
             "album": "Noches de Quito", "fecha_agregada": "Hace 1 mes",    "duracion": "3:50"},
        ],
    }
    return render(request, "core/playlist.html", context)

# ─────────────────────────────────────────────
# ARTISTA (panel)
# ─────────────────────────────────────────────
def artista_dashboard_view(request):
    context = {
        "es_artista": True,
        "estadisticas": {
            "oyentes_mensuales":    "45,230",
            "reproducciones_totales": "1,204,500",
            "seguidores":           "12,400",
        },
        "top_canciones": [
            {"numero": 1, "titulo": "Amanecer Neón",  "album": "Sintético",
             "reproducciones": "540,000", "color": "1a0d2e"},
            {"numero": 2, "titulo": "Vuelo Nocturno", "album": "Sintético",
             "reproducciones": "320,100", "color": "001a1a"},
            {"numero": 3, "titulo": "Ecos del Valle", "album": "Sintético",
             "reproducciones": "115,400", "color": "0d1422"},
        ],
        "top_albumes": [
            {"titulo": "Sintético",       "anio": "2023",
             "reproducciones": "860,100", "color": "f5a623"},
            {"titulo": "Ecos del Cotopaxi","anio": "2022",
             "reproducciones": "344,000", "color": "1a0d2e"},
        ],
    }
    return render(request, "core/artista_dashboard.html", context)

def regalias_view(request):
    context = {
        "es_artista": True,
        "resumen": {
            "mes_actual": "Mayo 2026",
            "total_reproducciones": "975,500",
            "ganancias_estimadas":  "$3,902.00",
            "tasa_por_stream":      "$0.004",
        },
        "desglose": [
            {"cancion": "Amanecer Neón",  "reproducciones": "540,000", "ganancia": "$2,160.00"},
            {"cancion": "Vuelo Nocturno", "reproducciones": "320,100", "ganancia": "$1,280.40"},
            {"cancion": "Ecos del Valle", "reproducciones": "115,400", "ganancia": "$461.60"},
        ],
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
    context = {
        "persona": {
            "nombrePersona":         "Mateo",
            "apellidoPersona":       "Sánchez",
            "correoPersona":         "mateo@vibesync.com",
            "anioNacimientoPersona": "2000-01-01",
        },
        "usuario": {
            "usernameUsuario": "mateo_dev",
            "ciudadUsuario":   "Quito",
        },
    }
    return render(request, "core/perfil.html", context)

def suscripcion_view(request):
    context = {
        "usuario": {
            "tipoSuscripcion":  "Premium",
            "metodoPago":       "Tarjeta •••• 4242",
            "estadoSuscripcion":"Activo",
        }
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
