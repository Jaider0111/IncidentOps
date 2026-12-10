# Roadmap de IncidentOps

Visión de producto y operaciones para este ciclo de entregas. Describe **qué** valor se entrega en cada hito, no **cómo** se implementa; los contratos y decisiones técnicas se acuerdan en la especificación de cada hito.

| Hito | Nombre | Resultado esperado para el negocio |
|------|--------|------------------------------------|
| **H001** | Triaje multi-interfaz | Clasificar y enrutar de forma determinista un reporte de incidente, sin guardarlo, para consumo inmediato desde web y terminal. |
| **H002** | Resumen de incidentes activos | Consultar los incidentes actualmente activos, cuántos incumplieron su SLA y filtrarlos por componente, desde web y terminal. |
| **H003** | Ciclo de vida, duplicados y SLA | Registrar los incidentes entrantes de forma persistente, alertar si ya existe otro equivalente abierto y auditar su SLA en cualquier instante de referencia. |
| **H004** | Persistencia relacional dedicada y runtime en contenedores | Ejecutar el servicio de forma reproducible en contenedores, con una base de datos relacional dedicada y un chequeo real de conectividad operativa. |
| **H005** | Triaje Agéntico con Respaldo Determinista | Sustituir las reglas literales de severidad, componente, equipo y clave de correlación por un agente inteligente que use el historial de incidentes similares como referencia, preservando el motor determinista como respaldo automático en REST, CLI y MCP. |
| **H006** | Evaluación Sistemática de Agentes (Graders & Evals) | Disponer de una suite reproducible que compare cuantitativamente los clasificadores deterministas heredados frente a los agentes LangGraph en métricas exactas y calidad de justificación (LLM-as-a-Judge), sobre una plataforma de evaluación autohospedada en contenedores. |
