{{- define "physical-ai.name" -}}
{{- $name := printf "%s-%s" .Release.Name .Chart.Name -}}
{{- if gt (len $name) 63 -}}
{{ printf "%s-%s" (trunc 54 $name | trimSuffix "-") (sha256sum $name | trunc 8) }}
{{- else -}}
{{ $name }}
{{- end -}}
{{- end -}}

{{- define "physical-ai.selector" -}}
app.kubernetes.io/name: {{ .Chart.Name | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}

{{- define "physical-ai.labels" -}}
{{ include "physical-ai.selector" . }}
app.kubernetes.io/managed-by: {{ .Release.Service | quote }}
app.kubernetes.io/part-of: physical-ai
{{- end -}}

{{- define "physical-ai.metadata" -}}
name: {{ include "physical-ai.name" . }}
namespace: {{ .Release.Namespace | quote }}
labels:
  {{- include "physical-ai.labels" . | nindent 2 }}
{{- end -}}

{{- define "physical-ai.serviceAccount" -}}
apiVersion: v1
kind: ServiceAccount
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
automountServiceAccountToken: false
{{- end -}}

{{- define "physical-ai.resources" -}}
resources:
  {{- toYaml .Values.resources | nindent 2 }}
{{- end -}}

{{- define "physical-ai.service" -}}
apiVersion: v1
kind: Service
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
spec:
  selector:
    {{- include "physical-ai.selector" . | nindent 4 }}
  ports:
    - name: http
      port: {{ .Values.service.port }}
      targetPort: http
{{- end -}}

{{- define "physical-ai.viewerRoute" -}}
{{- if .Values.viewer.enabled }}
apiVersion: route.openshift.io/v1
kind: Route
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
spec:
  to:
    kind: Service
    name: {{ include "physical-ai.name" . }}
  port:
    targetPort: http
  tls:
    termination: edge
    insecureEdgeTerminationPolicy: Redirect
{{- end }}
{{- end -}}

{{- define "physical-ai.networkPolicy" -}}
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
spec:
  podSelector:
    matchLabels:
      {{- include "physical-ai.selector" . | nindent 6 }}
  policyTypes: [Ingress]
  ingress:
    - ports:
        - protocol: TCP
          port: http
      from:
        - podSelector:
            matchLabels:
              {{- include "physical-ai.selector" . | nindent 14 }}
        {{- if .Values.viewer.enabled }}
        - namespaceSelector:
            matchLabels:
              network.openshift.io/policy-group: ingress
        {{- end }}
{{- end -}}
