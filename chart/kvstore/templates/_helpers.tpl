{{/* Common labels for every object in this release. */}}
{{- define "kvstore.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end }}

{{/* Object names: <release>-server, <release>-client, <release>-redis */}}
{{- define "kvstore.server" -}}{{ .Release.Name }}-server{{- end }}
{{- define "kvstore.client" -}}{{ .Release.Name }}-client{{- end }}
{{- define "kvstore.redis" -}}{{ .Release.Name }}-redis{{- end }}

{{- define "kvstore.image" -}}{{ .Values.image.repository }}:{{ .Values.image.tag }}{{- end }}
