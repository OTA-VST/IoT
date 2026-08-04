{{/*
Expand the name of the chart.
*/}}
{{- define "iot.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create chart label.
*/}}
{{- define "iot.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels applied to every resource.
*/}}
{{- define "iot.labels" -}}
helm.sh/chart: {{ include "iot.chart" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Selector labels for a given component.
Usage: include "iot.selectorLabels" (dict "component" "api-server" "Values" .Values "Release" .Release)
*/}}
{{- define "iot.selectorLabels" -}}
app.kubernetes.io/name: {{ .component }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Image helper: prepend global registry if set.
Usage: include "iot.image" (dict "image" .Values.apiServer.image "Values" .Values)
*/}}
{{- define "iot.image" -}}
{{- if .Values.global.imageRegistry -}}
{{ .Values.global.imageRegistry }}{{ .image }}
{{- else -}}
{{ .image }}
{{- end }}
{{- end }}

{{/*
Namespace helper.
*/}}
{{- define "iot.namespace" -}}
{{ .Values.global.namespace }}
{{- end }}
