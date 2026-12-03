// Reference template for Azure Container Apps, PostgreSQL Flexible Server and Azure OpenAI with managed identity.
// Reference only: this template was NOT deployed or validated against Azure in this build.
targetScope = 'resourceGroup'

@description('Short prefix for resource names')
param prefix string = 'p27'
param location string = resourceGroup().location
@description('Container image for the API (built from backend/Dockerfile)')
param apiImage string
@description('Container image for the UI (built from frontend/Dockerfile)')
param uiImage string
@secure()
@description('PostgreSQL administrator password. Store in Key Vault in real use.')
param dbPassword string
@description('Existing Azure OpenAI account name, or empty to skip model wiring (fixture mode)')
param openAiAccountName string = ''

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs'
  location: location
  properties: { retentionInDays: 30, sku: { name: 'PerGB2018' } }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${prefix}-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }
}

resource db 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: '${prefix}-pg'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    administratorLogin: 'p27'
    administratorLoginPassword: dbPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
  }
}

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-api'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      ingress: { external: false, targetPort: 8000 }
      secrets: [ { name: 'db-password', value: dbPassword } ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          env: [
            { name: 'MODEL_PROVIDER', value: empty(openAiAccountName) ? 'fixture' : 'azure' }
            { name: 'ENABLE_FAULT_INJECTION', value: 'false' }
            { name: 'DATABASE_URL', secretRef: 'db-password' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 1 }
    }
  }
}

resource ui 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-ui'
  location: location
  properties: {
    managedEnvironmentId: env.id
    configuration: { ingress: { external: true, targetPort: 8080 } }
    template: {
      containers: [ { name: 'ui', image: uiImage, env: [ { name: 'BACKEND_UPSTREAM', value: 'http://${api.name}:8000' } ] } ]
      scale: { minReplicas: 0, maxReplicas: 2 }
    }
  }
}

output uiFqdn string = ui.properties.configuration.ingress.fqdn
