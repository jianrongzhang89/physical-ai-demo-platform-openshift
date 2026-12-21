{{/* Routers accept only bridge pods in the same namespace and Helm release. */}}
{{- define "physical-ai.zenohRouter" -}}
{{- $name := include "physical-ai.name" . -}}
apiVersion: v1
kind: Service
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
spec:
  selector:
    {{- include "physical-ai.selector" . | nindent 4 }}
    app.kubernetes.io/component: router
  ports: [{name: zenoh, port: {{ .Values.routerPort }}, targetPort: zenoh}]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
spec:
  replicas: 1
  strategy: {type: Recreate}
  selector:
    matchLabels:
      {{- include "physical-ai.selector" . | nindent 6 }}
      app.kubernetes.io/component: router
  template:
    metadata:
      labels:
        {{- include "physical-ai.labels" . | nindent 8 }}
        app.kubernetes.io/component: router
      annotations: {checksum/config: {{ include (print $.Template.BasePath "/config.yaml") . | sha256sum }}}
    spec:
      automountServiceAccountToken: false
      serviceAccountName: {{ $name }}
      {{- with .Values.routerNodeSelector }}
      nodeSelector: {{ . | toJson }}
      {{- end }}
      {{- with .Values.routerTolerations }}
      tolerations: {{ . | toJson }}
      {{- end }}
      containers:
        - name: router
          image: {{ .Values.routerImage | quote }}
          args: ["-c", "/config/router.json"]
          ports: [{name: zenoh, containerPort: {{ .Values.routerPort }}}]
          readinessProbe: {tcpSocket: {port: zenoh}, periodSeconds: 2}
          securityContext: {runAsNonRoot: true, readOnlyRootFilesystem: true, allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}, seccompProfile: {type: RuntimeDefault}}
          resources: {requests: {cpu: 500m, memory: 128Mi}, limits: {cpu: "2", memory: 512Mi}}
          volumeMounts: [{name: config, mountPath: /config, readOnly: true}]
      volumes: [{name: config, configMap: {name: {{ $name }}}}]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  {{- include "physical-ai.metadata" . | nindent 2 }}
spec:
  podSelector:
    matchLabels:
      {{- include "physical-ai.selector" . | nindent 6 }}
      app.kubernetes.io/component: router
  policyTypes: [Ingress, Egress]
  egress: []
  ingress:
    - from:
        - podSelector:
            matchLabels:
              {{- include "physical-ai.selector" . | nindent 14 }}
              physical-ai/zenoh-client: "true"
      ports: [{protocol: TCP, port: {{ .Values.routerPort }}}]
{{- end -}}

{{- define "physical-ai.zenohBridge" -}}
- name: {{ default "bridge" .name }}
  image: {{ .root.Values.bridgeImage | quote }}
  args: ["-c", {{ printf "/config/%s.json" .role | quote }}]
  env:
    - {name: ROS_DOMAIN_ID, value: {{ .domain | quote }}}
    - {name: ROS_DISTRO, value: jazzy}
    - {name: CYCLONEDDS_URI, value: "file:///config/cyclonedds.xml"}
  securityContext: {runAsNonRoot: true, allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}, seccompProfile: {type: RuntimeDefault}}
  resources: {requests: {cpu: 500m, memory: 128Mi}, limits: {cpu: "2", memory: 512Mi}}
  volumeMounts: [{name: config, mountPath: /config, readOnly: true}]
{{- end -}}
