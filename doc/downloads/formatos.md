# Formatos de Leonardo

| Extensión | Contenido | Uso habitual |
| --- | --- | --- |
| .md, .markdown | Texto Markdown | Notas y documentación con enlaces relativos |
| .mdlf | Metadatos JSON y cuerpo Markdown | Definir un documento, formulario o plantilla |
| .mdlr | La misma estructura con valores de respuesta | Abrir directamente en modo de cumplimentación |
| .mdlz | ZIP con un único MDLF o MDLR y sus recursos locales | Mover el conjunto sin perder imágenes relativas |

## Del documento a la respuesta

En un MDLF el primer renglón es `---`. A continuación se escribe un objeto JSON con el marcador `"format": "mdlf"`, la versión y los datos del documento. Otra línea `---` separa los metadatos del cuerpo Markdown. Conserva saltos de línea y espacios al transformar el cuerpo.

Compara la [solicitud](../format/examples/request.mdlf) y su [respuesta](../format/examples/request.mdlr). Ambas usan el mismo esquema. La extensión MDLR indica cómo abrir el archivo y no impide que otra persona lo edite. No la utilices como prueba de autenticidad.

Para distribuir una [factura con membrete](../format/examples/invoice/invoice.mdlf), incluye la carpeta de imágenes manteniendo sus rutas relativas en el MDLZ. No basta con cambiar la extensión de un archivo de texto. Prueba a abrir el paquete desde otra carpeta antes de enviarlo.

## Recursos para implementadores

- [Especificación completa en inglés](../format/README.md) con reglas de empaquetado, campos, presentación y validación.
- [Esquema v1](../format/mdlf-v1.schema.json) y [esquema v2](../format/mdlf-v2.schema.json). Selecciona el esquema declarado por el documento.
- [Formulario con validaciones](../format/examples/form-showcase/README.md), [rúbricas](../format/examples/rubrics/inspection.mdlf) y [firma guiada v2](../format/examples/guided-signing.mdlf).

Validar el JSON no comprueba por sí solo las rutas de recursos, el contenido de un ZIP ni la validez de una firma.
