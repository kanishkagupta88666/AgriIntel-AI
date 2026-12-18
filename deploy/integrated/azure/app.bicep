// Stage 2: the public app (no sign-in by default; set publicAccess false for the Basic-auth review mode). Run only after the stage 1 transfer is verified.
param location string
@secure()
@description('Keep the previous startup script mounted for the r3 rollback revision.')
param rollbackStart string = ''
param registryName string
param storageName string
@description('Set false for a first private start with no public address.')
param external bool = true
@secure()
param viewerKey string
@secure()
param managerKey string
@secure()
param financeKey string
@secure()
@description('Empty keeps deterministic answers.')
param geminiKey string = ''
@description('Owner confirmed in AI Studio that the key belongs to a free-tier project without billing.')
param geminiFreeConfirmed bool = false
@secure()
@description('Empty disables Slack.')
param slackWebhook string = ''
@description('Open the dashboard with no sign-in. Private records and privileged actions stay behind the role keys. False restores the Basic-auth review mode.')
param publicAccess bool = true
@description('Owner-authorized: post the synthetic morning briefing to Slack weekdays 08:00 America/Chicago, once per date. Needs slackWebhook; with no webhook nothing is sent.')
param slackBriefing bool = true
@description('Daily caps for anonymous use. Stored in the private ledger container, UTC day. Protect free-tier allowances.')
param dailyAsks int = 400
param dailyLlmCalls int = 250
@description('Exact alert keys the owner authorized, comma separated. Empty sends nothing.')
param slackAlerts string = ''

@description('Image manifest digest. deploy.sh passes AGRI_IMAGE_DIGEST. The default is the r3 release.')
param imageDigest string = 'sha256:62afee188654210b969549dfcb94e2d1ce04eca9719fcf7f422a4c1f1d3f7466'
@description('SHA-256 of the private artifact tar. deploy.sh passes AGRI_ARTIFACT_SHA.')
param artifactSha string = '34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0'
@description('Plain model settings such as GEMINI_MODEL. They change without a rebuild. Gemini still needs the confirmation.')
param modelSettings object = {}
@description('Weekday window (KEDA cron, DST-aware) that brings up one replica around the 08:00 America/Chicago briefing. The cooldown keeps the replica up after the window end so the send and ledger save finish. Express environments reject custom scale rules, so this needs a workload-profiles environment.')
param dailyWindow bool = true
param cronTimezone string = 'America/Chicago'
param cronStart string = '55 7 * * 1-5'
param cronEnd string = '15 8 * * 1-5'

var digest = imageDigest
var bundle = '${artifactSha}.tar'
var name = 'agriintel'
var modelEnv = [for s in items(modelSettings): { name: s.key, value: s.value }]
var useGemini = geminiFreeConfirmed && !empty(geminiKey)
var useSlack = !empty(slackWebhook) && (!empty(slackAlerts) || slackBriefing)
var blobRoot = 'https://${storageName}.blob.${az.environment().suffixes.storage}'
var keySecrets = concat(
  [
    { name: 'viewer', value: viewerKey }
    { name: 'manager', value: managerKey }
    { name: 'finance', value: financeKey }
  ],
  useGemini ? [{ name: 'gemini', value: geminiKey }] : [],
  useSlack ? [{ name: 'slack', value: slackWebhook }] : []
)

resource pullIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'agriintel-pull'
}

resource appIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'agriintel-app'
}

resource registry 'Microsoft.ContainerRegistry/registries@2025-04-01' existing = {
  name: registryName
}

resource managedEnv 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: 'agriintel-env'
  location: location
  properties: {
    // Explicit: left unset, this subscription's service default created an Express environment.
    environmentMode: 'WorkloadProfiles'
    // No log workspace, so no log ingestion cost. Live log streaming still works.
    workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]
  }
}

resource app 'Microsoft.App/containerApps@2025-07-01' = {
  name: name
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${pullIdentity.id}': {}, '${appIdentity.id}': {} }
  }
  properties: {
    environmentId: managedEnv.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: external, targetPort: 3000, transport: 'http', allowInsecure: false }
      registries: [{ server: registry.properties.loginServer, identity: pullIdentity.id }]
      secrets: concat(keySecrets, empty(rollbackStart) ? [] : [{ name: 'hosted-start', value: rollbackStart }], [
        { name: 'hosted-start-r4', value: loadTextContent('../hosted_start.py') }
      ])
    }
    template: {
      containers: [
        {
          name: name
          image: '${registry.properties.loginServer}/agriintel/integrated@${digest}'
          command: ['python', '/run/hosted/hosted_start.py']
          resources: { cpu: json('2.0'), memory: '4Gi' }
          env: concat([
            {
              name: 'AGRI_HTTPS_HOST'
              value: '${name}.${external ? '' : 'internal.'}${managedEnv.properties.defaultDomain}'
            }
            { name: 'AGRI_BLOB_URL', value: '${blobRoot}/artifacts/${bundle}' }
            { name: 'AGRI_LEDGER_URL', value: '${blobRoot}/ledger/ledger.tar' }
            { name: 'AGRI_BLOB_CLIENT_ID', value: appIdentity.properties.clientId }
            { name: 'AGRIINTEL_FREE_PROJECT_CONFIRMED', value: useGemini ? '1' : '0' }
            { name: 'AGRI_SLACK_ALERTS', value: useSlack ? slackAlerts : '' }
            { name: 'AGRI_SLACK_BRIEFING', value: useSlack && slackBriefing ? '1' : '0' }
            { name: 'AGRI_PUBLIC_ACCESS', value: publicAccess ? '1' : '0' }
            { name: 'AGRI_DAILY_ASKS', value: string(dailyAsks) }
            { name: 'AGRI_DAILY_LLM_CALLS', value: string(dailyLlmCalls) }
          ], modelEnv)
          volumeMounts: [
            { volumeName: 'keys', mountPath: '/run/keys' }
            { volumeName: 'hosted', mountPath: '/run/hosted' }
          ]
          probes: [
            // Azure allows at most 10 failures, so a long period gives about 8 minutes to start.
            {
              type: 'Startup'
              httpGet: { path: '/healthz', port: 3000 }
              initialDelaySeconds: 30
              periodSeconds: 45
              timeoutSeconds: 5
              failureThreshold: 10
            }
            {
              type: 'Readiness'
              httpGet: { path: '/healthz', port: 3000 }
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Liveness'
              httpGet: { path: '/healthz', port: 3000 }
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      volumes: [
        {
          name: 'keys'
          storageType: 'Secret'
          secrets: [for s in map(keySecrets, k => k.name): { secretRef: s, path: s }]
        }
        {
          name: 'hosted'
          storageType: 'Secret'
          secrets: [{ secretRef: 'hosted-start-r4', path: 'hosted_start.py' }]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1
        // Replica stays up this long after the cron window ends: the send and the ledger save finish first.
        cooldownPeriod: 600
        pollingInterval: 30
        // Default request-driven wake-up. Optionally also one short daily window (KEDA cron).
        rules: dailyWindow
          ? [
              { name: 'http', http: { metadata: { concurrentRequests: '10' } } }
              {
                name: 'daily-window'
                custom: {
                  type: 'cron'
                  metadata: { timezone: cronTimezone, start: cronStart, end: cronEnd, desiredReplicas: '1' }
                }
              }
            ]
          : []
      }
    }
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'
