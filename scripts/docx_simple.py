"""Generador minimo de documentos Word (.docx) con la libreria estandar de Python.

Un .docx es un ZIP con archivos XML (WordprocessingML). Este modulo arma esos XML a partir de una
lista de bloques sencillos: titulos, parrafos con **negrita** y `codigo`, listas, tablas, figuras,
tabla de contenido y saltos de pagina. Se escribio para el informe final (Hito 8) y no necesita
instalar nada (ni python-docx ni LibreOffice).
"""
import os
import re
import struct
import zipfile
from xml.sax.saxutils import escape

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')

FUENTE = "Calibri"
COLOR_TITULO = "1F3864"
ANCHO_TEXTO = 9360          # carta (12240) menos margenes de 1440 a cada lado, en DXA (1/20 de punto)
EMU_POR_DXA = 635


def _t(texto):
    return f'<w:t xml:space="preserve">{escape(texto)}</w:t>'


def _runs(texto, base=""):
    """Convierte **negrita**, *cursiva* y `codigo` en runs de Word."""
    salida = []
    for trozo in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", texto):
        if not trozo:
            continue
        props = base
        if trozo.startswith("**"):
            trozo, props = trozo[2:-2], props + "<w:b/>"
        elif trozo.startswith("`"):
            trozo, props = trozo[1:-1], props + '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:sz w:val="19"/>'
        elif trozo.startswith("*") and trozo.endswith("*") and len(trozo) > 2:
            trozo, props = trozo[1:-1], props + "<w:i/>"
        salida.append(f"<w:r>{f'<w:rPr>{props}</w:rPr>' if props else ''}{_t(trozo)}</w:r>")
    return "".join(salida)


def _tam_png(ruta):
    with open(ruta, "rb") as fh:
        cab = fh.read(24)
    if cab[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{ruta} no es PNG")
    return struct.unpack(">II", cab[16:24])


class Documento:
    def __init__(self, titulo="", autores=""):
        self.cuerpo, self.imagenes, self.titulo, self.autores = [], [], titulo, autores
        self.n_listas, self.n_figuras, self.n_tablas = 0, 0, 0

    # ------------------------------------------------------------------ bloques
    def parrafo(self, texto="", estilo=None, alineacion=None, antes=None, despues=None, tam=None, color=None,
                negrita=False, mantener=False, salto_antes=False):
        ppr = ""
        if estilo:
            ppr += f'<w:pStyle w:val="{estilo}"/>'
        if salto_antes:
            ppr += "<w:pageBreakBefore/>"
        if mantener:
            ppr += "<w:keepNext/>"
        if antes is not None or despues is not None:
            ppr += f'<w:spacing w:before="{antes or 0}" w:after="{despues if despues is not None else 120}"/>'
        if alineacion:
            ppr += f'<w:jc w:val="{alineacion}"/>'
        base = (f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>' if tam else "") + \
               (f'<w:color w:val="{color}"/>' if color else "") + ("<w:b/>" if negrita else "")
        self.cuerpo.append(f"<w:p><w:pPr>{ppr}</w:pPr>{_runs(texto, base)}</w:p>")

    def titulo1(self, texto, salto=True):
        # pageBreakBefore en el propio titulo: un parrafo aparte con salto podia dejar una pagina en blanco.
        # Por lo mismo se quita el parrafo vacio que cierra una lista o una tabla justo antes del capitulo.
        vacios = ('<w:p><w:pPr><w:spacing w:after="0"/></w:pPr></w:p>', '<w:p><w:pPr><w:spacing w:after="60"/></w:pPr></w:p>')
        if salto:
            while self.cuerpo and self.cuerpo[-1] in vacios:
                self.cuerpo.pop()
        self.parrafo(texto, "Ttulo1", salto_antes=salto)

    def titulo2(self, texto):
        self.parrafo(texto, "Ttulo2")

    def titulo3(self, texto):
        self.parrafo(texto, "Ttulo3")

    def p(self, texto):
        self.parrafo(texto, "Normal", alineacion="both")

    def lista(self, items, numerada=False):
        self.n_listas += 1
        num_id = 100 + self.n_listas if numerada else 1
        if numerada:
            self._listas_numeradas = getattr(self, "_listas_numeradas", []) + [num_id]
        for it in items:
            self.cuerpo.append(f'<w:p><w:pPr><w:pStyle w:val="Prrafodelista"/><w:numPr><w:ilvl w:val="0"/>'
                               f'<w:numId w:val="{num_id}"/></w:numPr><w:spacing w:after="60"/><w:jc w:val="both"/></w:pPr>'
                               f"{_runs(it)}</w:p>")
        self.cuerpo.append('<w:p><w:pPr><w:spacing w:after="0"/></w:pPr></w:p>')

    def salto_pagina(self):
        self.cuerpo.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')

    def tabla(self, encabezados, filas, anchos=None, titulo=None, nota=None, tam=18):
        if titulo:
            self.n_tablas += 1
            self.parrafo(f"**Tabla {self.n_tablas}.** {titulo}", "Descripcin", mantener=True)
        n = len(encabezados)
        anchos = anchos or [1] * n
        total = sum(anchos)
        dxa = [int(ANCHO_TEXTO * a / total) for a in anchos]
        dxa[-1] = ANCHO_TEXTO - sum(dxa[:-1])
        borde = '<w:{0} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>'
        bordes = "".join(borde.format(b) for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
        xml = [f'<w:tbl><w:tblPr><w:tblW w:w="{ANCHO_TEXTO}" w:type="dxa"/><w:tblBorders>{bordes}</w:tblBorders>'
               '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="40" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
               '<w:bottom w:w="40" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>']
        xml += [f'<w:gridCol w:w="{w}"/>' for w in dxa]
        xml.append("</w:tblGrid>")

        # Las tablas cortas no se parten entre paginas: cada fila "se mantiene con la siguiente" (keepNext)
        juntar = len(filas) <= 14

        def celda(texto, w, cabecera, unir=False):
            sombra = '<w:shd w:val="clear" w:color="auto" w:fill="DCE3EE"/>' if cabecera else ""
            base = f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>' + ("<w:b/>" if cabecera else "")
            parrafos = "".join(f'<w:p><w:pPr>{"<w:keepNext/>" if unir else ""}<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
                               f"{_runs(linea, base)}</w:p>" for linea in str(texto).split("\n"))
            return f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{sombra}</w:tcPr>{parrafos}</w:tc>'

        xml.append('<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' +
                   "".join(celda(h, w, True, True) for h, w in zip(encabezados, dxa)) + "</w:tr>")
        for k, fila in enumerate(filas):
            unir = juntar and k < len(filas) - 1
            xml.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>' +
                       "".join(celda(c, w, False, unir) for c, w in zip(fila, dxa)) + "</w:tr>")
        xml.append("</w:tbl>")
        self.cuerpo.append("".join(xml))
        if nota:
            self.parrafo(nota, "Nota")
        else:
            self.cuerpo.append('<w:p><w:pPr><w:spacing w:after="60"/></w:pPr></w:p>')

    def figura(self, ruta, descripcion, ancho_cm=16.0):
        ancho_px, alto_px = _tam_png(ruta)
        cx = int(ancho_cm * 360000)
        cy = int(cx * alto_px / ancho_px)
        alto_max = int(20 * 360000)
        if cy > alto_max:
            cy, cx = alto_max, int(alto_max * ancho_px / alto_px)
        self.imagenes.append(ruta)
        n = len(self.imagenes)
        rid = f"rIdImg{n}"
        nombre = escape(os.path.basename(ruta))
        dibujo = (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
                  f'<wp:docPr id="{n}" name="Imagen {n}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/>'
                  '</wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                  f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="{nombre}"/><pic:cNvPicPr/></pic:nvPicPr>'
                  f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                  f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                  '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
                  "</wp:inline></w:drawing></w:r>")
        self.cuerpo.append(f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="120" w:after="60"/><w:jc w:val="center"/></w:pPr>{dibujo}</w:p>')
        self.n_figuras += 1
        self.parrafo(descripcion, "Descripcin", alineacion="center")

    def tabla_contenido(self, texto_vacio="Clic derecho y “Actualizar campo” para ver la tabla de contenido."):
        self.cuerpo.append('<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
                           '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-2" \\h \\z \\u </w:instrText></w:r>'
                           f'<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r>{_t(texto_vacio)}</w:r>'
                           '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')

    # ------------------------------------------------------------------ partes fijas del paquete
    def _estilos(self):
        def estilo_p(id_, nombre, tam, color=None, negrita=False, antes=0, despues=120, nivel=None, cursiva=False,
                     jc=None, siguiente="Normal"):
            rpr = f'<w:rFonts w:ascii="{FUENTE}" w:hAnsi="{FUENTE}"/><w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>'
            rpr += ("<w:b/>" if negrita else "") + ("<w:i/>" if cursiva else "") + (f'<w:color w:val="{color}"/>' if color else "")
            ppr = f'<w:keepNext/><w:spacing w:before="{antes}" w:after="{despues}"/>' if nivel is not None else \
                f'<w:spacing w:before="{antes}" w:after="{despues}" w:line="264" w:lineRule="auto"/>'
            if nivel is not None:
                ppr += f'<w:outlineLvl w:val="{nivel}"/>'
            if jc:
                ppr += f'<w:jc w:val="{jc}"/>'
            return (f'<w:style w:type="paragraph" w:styleId="{id_}"><w:name w:val="{nombre}"/><w:basedOn w:val="Normal"/>'
                    f'<w:next w:val="{siguiente}"/><w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>')

        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<w:styles {NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{FUENTE}" w:hAnsi="{FUENTE}" '
                f'w:eastAsia="{FUENTE}" w:cs="{FUENTE}"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="es-CO"/></w:rPr>'
                '</w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr>'
                '</w:pPrDefault></w:docDefaults>'
                '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
                + estilo_p("Ttulo1", "heading 1", 32, COLOR_TITULO, True, 240, 160, 0)
                + estilo_p("Ttulo2", "heading 2", 26, COLOR_TITULO, True, 280, 100, 1)
                + estilo_p("Ttulo3", "heading 3", 23, "404040", True, 200, 80, 2)
                + estilo_p("Descripcin", "caption", 19, "404040", False, 40, 200, cursiva=True)
                + estilo_p("Nota", "Nota de tabla", 18, "595959", False, 40, 200, cursiva=True)
                + estilo_p("Prrafodelista", "List Paragraph", 22, None, False, 0, 60)
                + '<w:style w:type="paragraph" w:styleId="TDC1"><w:name w:val="toc 1"/><w:basedOn w:val="Normal"/>'
                  '<w:next w:val="Normal"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9350"/></w:tabs>'
                  '<w:spacing w:before="80" w:after="40"/></w:pPr><w:rPr><w:b/></w:rPr></w:style>'
                + '<w:style w:type="paragraph" w:styleId="TDC2"><w:name w:val="toc 2"/><w:basedOn w:val="Normal"/>'
                  '<w:next w:val="Normal"/><w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9350"/></w:tabs>'
                  '<w:spacing w:before="0" w:after="20"/><w:ind w:left="300"/></w:pPr></w:style>'
                + '<w:style w:type="character" w:styleId="Hipervnculo"><w:name w:val="Hyperlink"/>'
                  '<w:rPr><w:color w:val="1F3864"/></w:rPr></w:style>'
                + "</w:styles>")

    def _numeracion(self):
        vineta = ('<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
                  '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>'
                  '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="567" w:hanging="283"/></w:pPr></w:lvl></w:abstractNum>')
        numero = ('<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>'
                  '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/>'
                  '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="567" w:hanging="340"/></w:pPr></w:lvl></w:abstractNum>')
        nums = '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
        for nid in getattr(self, "_listas_numeradas", []):
            nums += (f'<w:num w:numId="{nid}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0">'
                     '<w:startOverride w:val="1"/></w:lvlOverride></w:num>')
        return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering {NS}>{vineta}{numero}{nums}</w:numbering>'

    def _pie(self):
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {NS}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
                '<w:r><w:rPr><w:sz w:val="18"/><w:color w:val="595959"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r>'
                '<w:r><w:rPr><w:sz w:val="18"/><w:color w:val="595959"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
                '<w:r><w:rPr><w:sz w:val="18"/><w:color w:val="595959"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r>'
                '<w:r><w:rPr><w:sz w:val="18"/><w:color w:val="595959"/></w:rPr><w:t>1</w:t></w:r>'
                '<w:r><w:rPr><w:sz w:val="18"/><w:color w:val="595959"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')

    def _encabezado(self, texto):
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {NS}><w:p><w:pPr><w:jc w:val="right"/>'
                '<w:pBdr><w:bottom w:val="single" w:sz="4" w:space="4" w:color="A6A6A6"/></w:pBdr></w:pPr>'
                f'<w:r><w:rPr><w:sz w:val="17"/><w:color w:val="7F7F7F"/></w:rPr>{_t(texto)}</w:r></w:p></w:hdr>')

    def guardar(self, ruta, encabezado=""):
        sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rIdHdr"/><w:footerReference w:type="default" r:id="rIdFtr"/>'
                '<w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
                'w:header="708" w:footer="708" w:gutter="0"/><w:titlePg/></w:sectPr>')
        documento = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {NS}><w:body>'
                     + "".join(self.cuerpo) + sect + "</w:body></w:document>")
        rels = ['<Relationship Id="rIdSty" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>',
                '<Relationship Id="rIdNum" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>',
                '<Relationship Id="rIdSet" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>',
                '<Relationship Id="rIdFtr" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>',
                '<Relationship Id="rIdHdr" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>']
        for i, _ in enumerate(self.imagenes, 1):
            rels.append(f'<Relationship Id="rIdImg{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                        f'Target="media/imagen{i}.png"/>')
        tipos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
                 '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                 '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                 '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
                 '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
                 '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
                 '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
                 '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                 '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
                 '</Types>')
        raiz = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
                '</Relationships>')
        core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                f'<dc:title>{escape(self.titulo)}</dc:title><dc:creator>{escape(self.autores)}</dc:creator>'
                '<dc:language>es-CO</dc:language></cp:coreProperties>')
        app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
               '<Application>scripts/docx_simple.py</Application></Properties>')
        ajustes = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings {NS}>'
                   '<w:defaultTabStop w:val="708"/><w:decimalSymbol w:val=","/><w:listSeparator w:val=";"/></w:settings>')
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", tipos)
            z.writestr("_rels/.rels", raiz)
            z.writestr("docProps/core.xml", core)
            z.writestr("docProps/app.xml", app)
            z.writestr("word/document.xml", documento)
            z.writestr("word/styles.xml", self._estilos())
            z.writestr("word/numbering.xml", self._numeracion())
            z.writestr("word/settings.xml", ajustes)
            z.writestr("word/footer1.xml", self._pie())
            z.writestr("word/header1.xml", self._encabezado(encabezado))
            z.writestr("word/_rels/document.xml.rels",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       + "".join(rels) + "</Relationships>")
            for i, img in enumerate(self.imagenes, 1):
                z.write(img, f"word/media/imagen{i}.png")
