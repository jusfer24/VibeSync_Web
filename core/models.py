from django.db import models

# ==========================================
# CATÁLOGOS E INDEPENDIENTES
# ==========================================
class Pais(models.Model):
    idPais = models.AutoField(primary_key=True, db_column='idPais')
    nombrePais = models.CharField(max_length=50, db_column='nombrePais')

    class Meta:
        managed = False
        db_table = '[Identidad].[Pais]'

    def __str__(self):
        return self.nombrePais

class Suscripcion(models.Model):
    idSuscripcion = models.AutoField(primary_key=True, db_column='idSuscripcion')
    tipoSuscripcion = models.CharField(max_length=50, db_column='tipoSuscripcion')

    class Meta:
        managed = False
        db_table = '[Negocio].[Suscripcion]'

    def __str__(self):
        return self.tipoSuscripcion

class Genero(models.Model):
    idGenero = models.AutoField(primary_key=True, db_column='idGenero')
    nombreGenero = models.CharField(max_length=50, db_column='nombreGenero')

    class Meta:
        managed = False
        db_table = '[Musica].[Genero]'

    def __str__(self):
        return self.nombreGenero

class Empresa(models.Model):
    RUCEmpresa = models.BigIntegerField(primary_key=True, db_column='RUCEmpresa')
    RazonSocialEmpresa = models.CharField(max_length=100, db_column='RazonSocialEmpresa')

    class Meta:
        managed = False
        db_table = '[Negocio].[Empresa]'

    def __str__(self):
        return self.RazonSocialEmpresa


class Reproduccion(models.Model):
    idReproduccion = models.AutoField(primary_key=True, db_column='idReproduccion')
    
    # Llave foránea hacia tu modelo Cancion
    cancion = models.ForeignKey(
        'Cancion', 
        on_delete=models.DO_NOTHING, # DO_NOTHING porque SQL Server ya maneja la integridad
        db_column='Cancion_ISRC_Cancion'
    )
    
    # Nota: Si tu tabla física tiene más columnas (como fechaReproduccion, idUsuario, etc.), 
    # puedes agregarlas aquí abajo. Para contar reproducciones, solo necesitamos estas dos.

    class Meta:
        managed = False  # Le dice a Django: "La tabla ya existe en SQL, no intentes crearla"
        db_table = '[Actividad].[Reproduccion]' # Mapea exactamente al esquema y tabla de tu BD

# ==========================================
# NÚCLEO DE IDENTIDAD (HERENCIA)
# ==========================================
class Persona(models.Model):
    idPersona = models.AutoField(primary_key=True, db_column='idPersona')
    nombrePersona = models.CharField(max_length=50, db_column='nombrePersona')
    apellidoPersona = models.CharField(max_length=50, null=True, blank=True, db_column='apellidoPersona')
    sexoPersona = models.CharField(max_length=20, default='Prefiero no Decirlo', db_column='sexoPersona')
    anioNacimientoPersona = models.DateField(db_column='anioNacimientoPersona')
    correoPersona = models.EmailField(unique=True, max_length=75, db_column='correoPersona')
    tipoPersona = models.CharField(max_length=10, db_column='tipoPersona')
    contrasenaPersona = models.CharField(max_length=255, db_column='contrasenaPersona')
    fotoPerfilPersona = models.BinaryField(null=True, blank=True, db_column='fotoPerfilPersona')

    class Meta:
        managed = False
        db_table = '[Identidad].[Persona]'

    def __str__(self):
        return f"{self.nombrePersona} {self.apellidoPersona} ({self.tipoPersona})"

class Usuario(models.Model):
    persona = models.OneToOneField(
        Persona, 
        on_delete=models.DO_NOTHING, 
        primary_key=True, 
        db_column='idPersona',
        related_name='perfil_usuario'
    )
    usernameUsuario = models.CharField(max_length=75, unique=True, db_column='usernameUsuario')
    ciudadUsuario = models.CharField(max_length=50, db_column='ciudadUsuario')
    metodoPago = models.CharField(max_length=25, null=True, blank=True, db_column='metodoPago')
    estadoSuscripcion = models.CharField(max_length=10, null=True, blank=True, db_column='estadoSuscripcion')
    
    # Llaves Foráneas Reales
    paisOrigen = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column='paisOrigenUsuario', related_name='usuarios_origen')
    paisResidencia = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column='paisResidenciaUsuario', related_name='usuarios_residencia')
    suscripcion = models.ForeignKey(Suscripcion, on_delete=models.DO_NOTHING, db_column='Suscripcion_idSuscripcion', null=True, blank=True)
    genero = models.ForeignKey(Genero, on_delete=models.DO_NOTHING, db_column='Genero_idGenero', null=True, blank=True)

    class Meta:
        managed = False
        db_table = '[Identidad].[Usuario]'

    def __str__(self):
        return self.usernameUsuario

class Artista(models.Model):
    persona = models.OneToOneField(
        Persona, 
        on_delete=models.DO_NOTHING, 
        primary_key=True, 
        db_column='idPersona',
        related_name='perfil_artista'
    )
    usernameArtista = models.CharField(max_length=50, unique=True, db_column='usernameArtista')
    apodoArtista = models.CharField(max_length=50, null=True, blank=True, db_column='apodoArtista')
    tipoArtista = models.CharField(max_length=50, db_column='tipoArtista')
    biografiaArtista = models.TextField(null=True, blank=True, db_column='biografiaArtista')
    
    # Llaves Foráneas Reales
    paisOrigen = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column='paisOrigen', related_name='artistas_origen')
    paisResidencia = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column='paisResidencia', related_name='artistas_residencia')
    genero = models.ForeignKey(Genero, on_delete=models.DO_NOTHING, db_column='Genero_idGenero')
    discografica = models.ForeignKey(Empresa, on_delete=models.DO_NOTHING, db_column='Discografia_RUCEmpresa')

    class Meta:
        managed = False
        db_table = '[Identidad].[Artista]'

    def __str__(self):
        return self.apodoArtista or self.usernameArtista

class Encargado(models.Model):
    persona = models.OneToOneField(
        Persona, 
        on_delete=models.DO_NOTHING, 
        primary_key=True, 
        db_column='idPersona',
        related_name='perfil_encargado'
    )
    telfEncargado = models.CharField(max_length=15, null=True, blank=True, db_column='telfEncargado')
    
    # Llaves Foráneas Reales
    paisSucursal = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column='paisSucursal', related_name='encargados_sucursal')
    empresa = models.ForeignKey(Empresa, on_delete=models.DO_NOTHING, db_column='Empresa_RUCEmpresa')

    class Meta:
        managed = False
        db_table = '[Identidad].[Encargado]'

    def __str__(self):
        return f"Encargado de {self.empresa.RazonSocialEmpresa}"

# ==========================================
# CATÁLOGO MUSICAL Y EVENTOS
# ==========================================
class Insignia(models.Model):
    idInsignia = models.AutoField(primary_key=True, db_column='idInsignia')
    nombreInsignia = models.CharField(max_length=50, db_column='nombreInsignia')
    detalleInsignia = models.CharField(max_length=200, db_column='detalleInsignia')

    class Meta:
        managed = False
        db_table = '[Gamificacion].[Insignia]'

class Album(models.Model):
    idAlbum = models.AutoField(primary_key=True, db_column='idAlbum')
    nombreAlbum = models.CharField(max_length=50, db_column='nombreAlbum')
    duracionAlbum = models.IntegerField(db_column='duracionAlbum') # Ahora es INT
    descripcionAlbum = models.CharField(max_length=500, null=True, blank=True, db_column='descripcionAlbum')
    portadaAlbum = models.BinaryField(null=True, blank=True, db_column='portadaAlbum') # varbinary
    
    genero = models.ForeignKey('Genero', on_delete=models.DO_NOTHING, db_column='Genero_idGenero')
    discografica = models.ForeignKey('Empresa', on_delete=models.DO_NOTHING, db_column='Discografia_RUCEmpresa')

    class Meta:
        managed = False
        db_table = '[Musica].[Album]'

class Cancion(models.Model):
    ISRC_Cancion = models.CharField(max_length=20, primary_key=True, db_column='ISRC_Cancion')
    nombreCancion = models.CharField(max_length=50, db_column='nombreCancion')
    duracionCancion = models.IntegerField(db_column='duracionCancion') # Ahora es INT
    letraCancion = models.TextField(null=True, blank=True, db_column='letraCancion')
    
    # Archivos Binarios
    fuenteCancion = models.BinaryField(db_column='fuenteCancion') # varbinary del audio
    portadaCancion = models.BinaryField(null=True, blank=True, db_column='portadaCancion') # varbinary
    
    # Llaves Foráneas
    insignia = models.ForeignKey(Insignia, on_delete=models.DO_NOTHING, null=True, blank=True, db_column='Insignia_idInsignia')
    album = models.ForeignKey(Album, on_delete=models.DO_NOTHING, db_column='Album_idAlbum', related_name='canciones')
    album_discografica_ruc = models.BigIntegerField(db_column='Album_Discografia_RUCEmpresa')

    class Meta:
        managed = False
        db_table = '[Musica].[Cancion]'
    
class Concierto(models.Model):
    idConcierto = models.AutoField(primary_key=True, db_column='idConcierto')
    nombreConcierto = models.CharField(max_length=25, db_column='nombreConcierto')
    descripcionConcierto = models.CharField(max_length=500, db_column='descripcionConcierto')
    aforoConcierto = models.IntegerField(db_column='aforoConcierto')
    fechaConcierto = models.DateTimeField(db_column='fechaConcierto')
    ciudadConcierto = models.CharField(max_length=25, db_column='ciudadConcierto')
    
    # Inyección directa de llaves foráneas para evitar errores del ORM
    discografica_ruc = models.BigIntegerField(db_column='Discografia_RUCEmpresa')
    pais_id = models.IntegerField(db_column='Pais_idPais')

    class Meta:
        managed = False
        db_table = '[Eventos].[Concierto]'

    def __str__(self):
        return self.nombreConcierto

