{{- define "tenants.users" -}}
{{- range $i := until (int .Values.userCount) }}user{{ add $i 1 }} {{ end -}}
{{- end -}}

{{- /* team of a user ("" if none): include "tenants.teamOf" (dict "root" $root "user" "user3") */}}
{{- define "tenants.teamOf" -}}
{{- $out := "" }}
{{- range $team, $members := .root.Values.teams }}{{ if has $.user $members }}{{ $out = $team }}{{ end }}{{ end }}
{{- $out -}}
{{- end -}}

{{- define "tenants.envConfigMap" -}}
apiVersion: v1
kind: ConfigMap
metadata:
  name: workshop-env
  namespace: {{ .ns }}
data:
  MAAS_URL: {{ .root.Values.endpoints.maasUrl | quote }}
  OPENAI_API_BASE: {{ .root.Values.endpoints.sharedModelBase | quote }}
  MODEL_NAME: {{ .root.Values.endpoints.modelName | quote }}
  LLM_BACKEND: "openai"
  JUDGE_MODEL_URL: {{ .root.Values.endpoints.sharedModelBase | quote }}
  JUDGE_MODEL_NAME: {{ .root.Values.endpoints.modelName | quote }}
  MLFLOW_TRACKING_URI: {{ .root.Values.endpoints.mlflowTrackingUri | quote }}
  MLFLOW_WORKSPACE: {{ .ns | quote }}
  MLFLOW_TRACKING_AUTH: "kubernetes-namespaced"
  ARBITER_PROMPT_SOURCE: "registry"
  ARBITER_PROMPT_ALIAS: "production"
  ARBITER_PROMPT_CACHE_TTL: "30"
  # mlflow.genai.evaluate defaults to 10 parallel predictions; 15 users x 10 arbiter pipelines
  # saturate the single shared GPU (requests then exceed the 600s route timeout)
  MLFLOW_GENAI_EVAL_MAX_WORKERS: "2"
  ARBITER_MAX_TOKENS: "8192"
  ARBITER_URL: {{ printf "http://arbiter.%s.svc:8000" .ns | quote }}
  WORKSHOP_NAMESPACE: {{ .ns | quote }}
  {{- with .team }}
  TEAM: {{ . | quote }}
  PIPELINE_NAMESPACE: {{ . | quote }}       # team pipeline server (Lab 4)
  {{- end }}
{{- end -}}

{{- define "tenants.dspa" -}}
apiVersion: datasciencepipelinesapplications.opendatahub.io/v1
kind: DataSciencePipelinesApplication
metadata:
  name: dspa
  namespace: {{ .ns }}
spec:
  dspVersion: v2
  apiServer:
    resources:
      requests: {cpu: 50m, memory: 256Mi}
      limits: {cpu: "1", memory: 1Gi}
    deploy: true
    enableOauth: true
    enableSamplePipeline: false
    cacheEnabled: true
    pipelineStore: kubernetes
  database:
    mariaDB:
      resources:
        requests: {cpu: 50m, memory: 256Mi}
        limits: {cpu: "1", memory: 1Gi}
      deploy: true
      pipelineDBName: mlpipeline
      pvcSize: 5Gi
      username: mlpipeline
  objectStorage:
    externalStorage:
      host: {{ .root.Values.pipelines.minioHost }}
      bucket: {{ printf "pipelines-%s" .ns }}
      region: us-east-1
      scheme: http
      s3CredentialsSecret:
        secretName: {{ .root.Values.pipelines.credentialsSecret }}
        accessKey: AWS_ACCESS_KEY_ID
        secretKey: AWS_SECRET_ACCESS_KEY
  workflowController:
    resources:
      requests: {cpu: 20m, memory: 128Mi}
      limits: {cpu: "500m", memory: 512Mi}
  mlmd:
    deploy: true
    envoy:
      resources:
        requests: {cpu: 20m, memory: 64Mi}
        limits: {cpu: "500m", memory: 512Mi}
    grpc:
      resources:
        requests: {cpu: 20m, memory: 64Mi}
        limits: {cpu: "500m", memory: 512Mi}
  persistenceAgent:
    resources:
      requests: {cpu: 20m, memory: 64Mi}
      limits: {cpu: "500m", memory: 512Mi}
    deploy: true
  scheduledWorkflow:
    resources:
      requests: {cpu: 20m, memory: 64Mi}
      limits: {cpu: "500m", memory: 512Mi}
    deploy: true
{{- end -}}
