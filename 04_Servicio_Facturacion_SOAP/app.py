import os
import xml.etree.ElementTree as ET
from decimal import Decimal
from flask import Flask, request, Response
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

app = Flask(__name__)
CORS(app)
DATABASE_URL = os.getenv("DATABASE_URL")

WSDL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<definitions name="FacturacionService"
    targetNamespace="http://distristore360.ec/soap/facturacion"
    xmlns:tns="http://distristore360.ec/soap/facturacion"
    xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
    xmlns:xsd="http://www.w3.org/2001/XMLSchema"
    xmlns="http://schemas.xmlsoap.org/wsdl/">
  <types>
    <xsd:schema targetNamespace="http://distristore360.ec/soap/facturacion">
      <xsd:element name="EmitirFacturaRequest">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="pedido_id" type="xsd:int"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
      <xsd:element name="EmitirFacturaResponse">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="numero" type="xsd:string"/>
            <xsd:element name="factura_xml" type="xsd:string"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
    </xsd:schema>
  </types>
  <message name="EmitirFacturaInput"><part name="parameters" element="tns:EmitirFacturaRequest"/></message>
  <message name="EmitirFacturaOutput"><part name="parameters" element="tns:EmitirFacturaResponse"/></message>
  <portType name="FacturacionPortType">
    <operation name="EmitirFactura">
      <input message="tns:EmitirFacturaInput"/>
      <output message="tns:EmitirFacturaOutput"/>
    </operation>
  </portType>
  <binding name="FacturacionBinding" type="tns:FacturacionPortType">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <operation name="EmitirFactura">
      <soap:operation soapAction="EmitirFactura"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
  </binding>
  <service name="FacturacionService">
    <port name="FacturacionPort" binding="tns:FacturacionBinding">
      <soap:address location="http://127.0.0.1:5004/soap"/>
    </port>
  </service>
</definitions>"""


def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def soap_fault(msg, status=400):
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <soap:Fault>
      <faultcode>soap:Client</faultcode>
      <faultstring>{msg}</faultstring>
    </soap:Fault>
  </soap:Body>
</soap:Envelope>"""
    return Response(xml, status=status, mimetype="text/xml; charset=utf-8")


@app.get("/soap")
def get_wsdl():
    if "wsdl" in request.args:
        return Response(WSDL_XML, mimetype="text/xml; charset=utf-8")
    return Response("Servicio SOAP de Facturación activo. Use ?wsdl", mimetype="text/plain")


@app.post("/soap")
def emitir_factura_soap():
    try:
        root = ET.fromstring(request.data)
        pedido_elem = root.find(".//{*}pedido_id")
        if pedido_elem is None or not pedido_elem.text:
            return soap_fault("Elemento pedido_id requerido en el SOAP Body")
        pedido_id = int(pedido_elem.text.strip())
    except Exception:
        return soap_fault("XML SOAP mal formado")

    with get_conn() as conn, conn.cursor() as cur:
        # 1. Evitar facturas duplicadas
        cur.execute("SELECT id FROM facturas WHERE pedido_id = %s;", (pedido_id,))
        if cur.fetchone():
            return soap_fault(f"El pedido {pedido_id} ya posee una factura emitida", 409)

        # 2. Obtener pedido y cliente
        cur.execute("""
            SELECT p.id, p.total, c.cedula, c.nombres, c.correo
            FROM pedidos p JOIN clientes c ON p.cliente_id = c.id
            WHERE p.id = %s;
        """, (pedido_id,))
        pedido = cur.fetchone()
        if not pedido:
            return soap_fault(f"Pedido {pedido_id} no encontrado", 404)

        cur.execute("""
            SELECT dp.cantidad, dp.precio, dp.subtotal, pr.nombre
            FROM detalle_pedido dp JOIN productos pr ON dp.producto_id = pr.id
            WHERE dp.pedido_id = %s;
        """, (pedido_id,))
        detalles = cur.fetchall()

        subtotal = Decimal(str(pedido["total"]))
        impuesto = (subtotal * Decimal("0.15")).quantize(Decimal("0.01"))
        total_con_iva = (subtotal + impuesto).quantize(Decimal("0.01"))
        numero_factura = f"FAC-001-{pedido_id:09d}"

        items_xml = "".join(
            f"<item><producto>{d['nombre']}</producto><cantidad>{d['cantidad']}</cantidad>"
            f"<precio>{d['precio']}</precio><subtotal>{d['subtotal']}</subtotal></item>"
            for d in detalles
        )
        factura_xml = (
            f"<factura><numero>{numero_factura}</numero>"
            f"<cliente><cedula>{pedido['cedula']}</cedula><nombres>{pedido['nombres']}</nombres></cliente>"
            f"<detalles>{items_xml}</detalles>"
            f"<subtotal>{subtotal}</subtotal><impuesto>{impuesto}</impuesto><total>{total_con_iva}</total></factura>"
        )

        cur.execute("""
            INSERT INTO facturas (pedido_id, numero, subtotal, impuesto, total, xml)
            VALUES (%s, %s, %s, %s, %s, %s);
        """, (pedido_id, numero_factura, subtotal, impuesto, total_con_iva, factura_xml))

        cur.execute("UPDATE pedidos SET estado = 'FACTURADO' WHERE id = %s;", (pedido_id,))
        conn.commit()

    envelope = f"""<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:tns="http://distristore360.ec/soap/facturacion">
  <soap:Body>
    <tns:EmitirFacturaResponse>
      <numero>{numero_factura}</numero>
      <subtotal>{subtotal}</subtotal>
      <impuesto>{impuesto}</impuesto>
      <total>{total_con_iva}</total>
      <factura_xml><![CDATA[{factura_xml}]]></factura_xml>
    </tns:EmitirFacturaResponse>
  </soap:Body>
</soap:Envelope>"""
    return Response(envelope, status=200, mimetype="text/xml; charset=utf-8")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5004, debug=False)