# Guion de exposición: consulta distribuida por cliente

**Duración estimada:** 1 minuto y 30 segundos

**Diapositiva:** [`Diapositiva_Consulta_Distribuida_B1_Final.pptx`](Diapositiva_Consulta_Distribuida_B1_Final.pptx)

## Preparación de la grabación

1. Inicie Docker Compose y compruebe que estén activos el coordinador, los cinco workers y la API.
2. Abra `http://localhost:8000/` y seleccione **Reporte por cliente**.
3. Mantenga visible la página del reporte. En la grabación, ejecute la consulta cuando el guion lo indique.
4. Para cerrar, puede mostrar la operación `GET /api/analytics/customer-sales` en `http://localhost:8000/docs`.

## Narración y acciones

### 0:00–0:12 | Contexto

**Acción:** muestre el panel del proyecto y abra **Reporte por cliente**.

**Diga:**

> En esta parte voy a generar un reporte del total de ventas por cliente usando la base distribuida del proyecto. La aplicación trabaja con PostgreSQL y Citus, y el clúster tiene cinco workers activos.

### 0:12–0:38 | Lectura de la consulta

**Acción:** señale las tablas y las condiciones `ON`; luego indique el `GROUP BY`.

**Diga:**

> La consulta relaciona `customers` con `sales` mediante `customer_id`. Después incorpora `sale_items` usando `customer_id` y `sale_id`, para sumar el detalle de cada venta. `COUNT DISTINCT` cuenta cada venta una sola vez, aunque tenga varias líneas, y `SUM` calcula el monto con cantidad por precio. Finalmente, `GROUP BY` consolida esos valores para cada cliente.

### 0:38–1:05 | Ejecución y distribución

**Acción:** pulse **Ejecutar consulta distribuida**. Muestre los indicadores y la lista de workers cuando termine.

**Diga:**

> Citus planificó 32 tareas y la ejecución consultó los cinco workers: Argentina, Chile, Colombia, Ecuador y Perú. Las tablas del reporte comparten `customer_id`, 32 shards y el grupo de colocación 2. Por eso, Citus puede ejecutar las uniones sobre shards compatibles y procesar el agregado de forma distribuida.

### 1:05–1:22 | Resultado y coordinación

**Acción:** muestre las primeras filas y, si el tiempo lo permite, abra la documentación de la API para comprobar la respuesta.

**Diga:**

> En el resultado, el cliente 00001 aparece con 11 ventas y un monto de 201 dólares con 2 centavos. El coordinador recibe el SQL, asigna las tareas a los workers y reúne la salida para devolver el reporte ordenado. En Swagger se puede verificar la respuesta del mismo endpoint.

### 1:22–1:30 | Cierre

**Acción:** deje visible la tabla de resultados.

**Diga:**

> Con esto queda demostrada la consulta distribuida, su agrupación por cliente y la participación de varios workers en la ejecución.

## Evidencia del paso a paso

1. **Consulta preparada en la página del proyecto:** [captura 10](../evidence/capturas/10_consulta_preparada.jpg).
2. **Ejecución y resultados reales, con 32 tareas y cinco workers:** [captura 11](../evidence/capturas/11_resultado_join_distribuido.jpg).
3. **Respuesta del endpoint en Swagger:** [captura 12](../evidence/capturas/12_respuesta_api_reporte.jpg).

## Consulta SQL

La versión completa y ejecutable está en [`db/05_reporte_ventas_por_cliente.sql`](../db/05_reporte_ventas_por_cliente.sql). El fragmento principal es:

```sql
JOIN sales AS s
  ON s.customer_id = c.customer_id
JOIN sale_items AS si
  ON si.customer_id = s.customer_id
 AND si.sale_id = s.sale_id
GROUP BY c.customer_id, c.full_name
```

La consulta completa usa `COUNT(DISTINCT s.sale_id)` y `SUM(si.quantity * si.unit_price)`.

## Alcance de la demostración

La ejecución observada corresponde al clúster de Docker Compose del proyecto. Los cinco workers son contenedores coordinados en el entorno de laboratorio; la prueba demuestra distribución lógica entre nodos del clúster, no entre cinco máquinas físicas independientes.
