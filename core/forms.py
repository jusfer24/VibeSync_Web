from django import forms
from .models import Persona, Usuario, Artista, Encargado, Album, Cancion, Concierto

class PersonaForm(forms.ModelForm):
    class Meta:
        model = Persona
        fields = ['nombrePersona', 'apellidoPersona', 'correoPersona', 'sexoPersona', 'anioNacimientoPersona', 'tipoPersona', 'contrasenaPersona']
        widgets = {
            'anioNacimientoPersona': forms.DateInput(attrs={'type': 'date', 'class': 'premium-input form-control'}),
            'contrasenaPersona': forms.PasswordInput(attrs={'class': 'premium-input form-control'}),
            # Forzamos las opciones de rol para que no existan errores de tipeo en la base
            'tipoPersona': forms.Select(
                choices=[('USUARIO', 'Oyente'), ('ARTISTA', 'Artista'), ('ENCARGADO', 'Encargado')],
                attrs={'class': 'premium-input form-select'}
            ),
            'nombrePersona': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'apellidoPersona': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'correoPersona': forms.EmailInput(attrs={'class': 'premium-input form-control'}),
            'sexoPersona': forms.TextInput(attrs={'class': 'premium-input form-control'}),
        }

class UsuarioForm(forms.ModelForm):
    class Meta:
        model = Usuario
        # Nota que ahora usamos los nombres de las relaciones, no las columnas físicas
        fields = ['usernameUsuario', 'ciudadUsuario', 'metodoPago', 'estadoSuscripcion', 'paisOrigen', 'paisResidencia', 'suscripcion', 'genero']
        widgets = {
            'usernameUsuario': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'ciudadUsuario': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'metodoPago': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'estadoSuscripcion': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            
            # Al ser ForeignKeys, Django generará los <select> automáticamente. 
            # Solo le inyectamos las clases CSS para que coincidan con tu frontend.
            'paisOrigen': forms.Select(attrs={'class': 'premium-input form-select'}),
            'paisResidencia': forms.Select(attrs={'class': 'premium-input form-select'}),
            'suscripcion': forms.Select(attrs={'class': 'premium-input form-select'}),
            'genero': forms.Select(attrs={'class': 'premium-input form-select'}),
        }

class ArtistaForm(forms.ModelForm):
    class Meta:
        model = Artista
        fields = ['usernameArtista', 'apodoArtista', 'tipoArtista', 'biografiaArtista', 'paisOrigen', 'paisResidencia', 'genero', 'discografica']
        widgets = {
            'usernameArtista': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'apodoArtista': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'tipoArtista': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'biografiaArtista': forms.Textarea(attrs={'class': 'premium-input form-control', 'rows': 3}),
            'paisOrigen': forms.Select(attrs={'class': 'premium-input form-select'}),
            'paisResidencia': forms.Select(attrs={'class': 'premium-input form-select'}),
            'genero': forms.Select(attrs={'class': 'premium-input form-select'}),
            'discografica': forms.Select(attrs={'class': 'premium-input form-select'}),
        }

class EncargadoForm(forms.ModelForm):
    class Meta:
        model = Encargado
        fields = ['telfEncargado', 'paisSucursal', 'empresa']
        widgets = {
            'telfEncargado': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'paisSucursal': forms.Select(attrs={'class': 'premium-input form-select'}),
            'empresa': forms.Select(attrs={'class': 'premium-input form-select'}),
        }

class AlbumForm(forms.ModelForm):
    class Meta:
        model = Album
        # Excluimos duracionAlbum y fechaCreacionAlbum para que se calculen automáticamente en backend
        fields = ['nombreAlbum', 'descripcionAlbum', 'genero', 'discografica']
        widgets = {
            'nombreAlbum': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'descripcionAlbum': forms.Textarea(attrs={'class': 'premium-input form-control', 'rows': 3}),
            'genero': forms.Select(attrs={'class': 'premium-input form-select'}),
            'discografica': forms.Select(attrs={'class': 'premium-input form-select'}),
        }

class CancionForm(forms.ModelForm):
    class Meta:
        model = Cancion
        # No incluimos el 'album' aquí porque lo vincularemos por código en la vista (Paso 4)
        fields = ['ISRC_Cancion', 'nombreCancion', 'duracionCancion', 'letraCancion']
        widgets = {
            'ISRC_Cancion': forms.TextInput(attrs={'class': 'premium-input form-control', 'placeholder': 'Ej. EC-QPM-26-00001'}),
            'nombreCancion': forms.TextInput(attrs={'class': 'premium-input form-control'}),
            'duracionCancion': forms.TimeInput(attrs={'type': 'time', 'step': '1', 'class': 'premium-input form-control'}),
            'letraCancion': forms.Textarea(attrs={'class': 'premium-input form-control', 'rows': 4}),
        }

# class ConciertoForm(forms.ModelForm):
#     class Meta:
#         model = Concierto
#         # Excluimos 'encargado' porque lo sacaremos de la sesión del usuario logueado
#         fields = ['nombreConcierto', 'fechaConcierto', 'ciudadConcierto', 'aforoConcierto', 'pais']
#         widgets = {
#             'nombreConcierto': forms.TextInput(attrs={'class': 'premium-input form-control'}),
#             'fechaConcierto': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'premium-input form-control'}),
#             'ciudadConcierto': forms.TextInput(attrs={'class': 'premium-input form-control'}),
#             'aforoConcierto': forms.NumberInput(attrs={'class': 'premium-input form-control'}),
#             'pais': forms.Select(attrs={'class': 'premium-input form-select'}),
#         }