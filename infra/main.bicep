// Main deployment: Function App + MI + Key Vault + App Insights + RBAC
targetScope = 'resourceGroup'

@description('Environment name (dev, test, prod)')
param environmentName string = 'dev'

@description('Azure region')
param location string = resourceGroup().location

@description('Fabric workspace GUID (manual Fabric artifact)')
param fabricWorkspaceId string

@description('Published Fabric Data Agent GUID')
param fabricDataAgentId string

@description('Entra tenant ID for SPN fallback')
param spTenantId string = ''

@description('SPN application (client) ID for Fabric API calls')
param spClientId string = ''

@description('Teams bot Microsoft App ID (Bot Framework)')
param microsoftAppId string = ''

@description('Create user-assigned managed identity')
param useUserAssignedIdentity bool = true

@description('CORS allowed origins (comma-separated or *)')
param corsAllowedOrigins string = '*'

@description('Rate limit requests per minute')
param rateLimitPerMinute int = 60

var suffix = uniqueString(resourceGroup().id, environmentName)
var namePrefix = 'fabchat-${environmentName}-${suffix}'
var functionAppName = take('fn-${namePrefix}', 60)
var storageName = take(replace('st${environmentName}${suffix}', '-', ''), 24)
var kvName = take('kv-${environmentName}-${suffix}', 24)
var appInsightsName = 'ai-${namePrefix}'
var planName = 'asp-${namePrefix}'
var identityName = 'id-${namePrefix}'
var logAnalyticsName = 'log-${namePrefix}'

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (useUserAssignedIdentity) {
  name: identityName
  location: location
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
  }
}

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    IngestionMode: 'LogAnalytics'
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: kvName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  sku: {
    name: 'Y1'
    tier: 'Dynamic'
  }
  properties: {
    reserved: true // Linux
  }
}

resource functionApp 'Microsoft.Web/sites@2023-12-01' = {
  name: functionAppName
  location: location
  kind: 'functionapp,linux'
  identity: useUserAssignedIdentity ? {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  } : {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      linuxFxVersion: 'Python|3.12'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      cors: {
        allowedOrigins: corsAllowedOrigins == '*' ? ['*'] : split(corsAllowedOrigins, ',')
        supportCredentials: false
      }
      appSettings: [
        { name: 'FUNCTIONS_EXTENSION_VERSION', value: '~4' }
        { name: 'FUNCTIONS_WORKER_RUNTIME', value: 'python' }
        { name: 'AzureWebJobsFeatureFlags', value: 'EnableWorkerIndexing' }
        { name: 'AzureWebJobsStorage', value: 'DefaultEndpointsProtocol=https;AccountName=${storage.name};EndpointSuffix=${environment().suffixes.storage};AccountKey=${storage.listKeys().keys[0].value}' }
        { name: 'WEBSITE_CONTENTAZUREFILECONNECTIONSTRING', value: 'DefaultEndpointsProtocol=https;AccountName=${storage.name};EndpointSuffix=${environment().suffixes.storage};AccountKey=${storage.listKeys().keys[0].value}' }
        { name: 'WEBSITE_CONTENTSHARE', value: toLower(functionAppName) }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'FABRIC_WORKSPACE_ID', value: fabricWorkspaceId }
        { name: 'FABRIC_DATA_AGENT_ID', value: fabricDataAgentId }
        { name: 'FABRIC_API_BASE_URL', value: 'https://api.fabric.microsoft.com' }
        { name: 'FABRIC_TOKEN_SCOPE', value: 'https://api.fabric.microsoft.com/.default' }
        { name: 'KEY_VAULT_URI', value: keyVault.properties.vaultUri }
        { name: 'KEY_VAULT_SP_SECRET_NAME', value: 'fabric-sp-client-secret' }
        { name: 'AZURE_TENANT_ID', value: spTenantId }
        { name: 'AZURE_CLIENT_ID', value: spClientId }
        { name: 'AZURE_MANAGED_IDENTITY_CLIENT_ID', value: useUserAssignedIdentity ? identity.properties.clientId : '' }
        { name: 'CORS_ALLOWED_ORIGINS', value: corsAllowedOrigins }
        { name: 'RATE_LIMIT_REQUESTS_PER_MINUTE', value: string(rateLimitPerMinute) }
        { name: 'CHAT_MAX_QUESTION_LENGTH', value: '2000' }
        { name: 'CHAT_REQUEST_TIMEOUT_SECONDS', value: '120' }
        { name: 'CHAT_MAX_RETRIES', value: '3' }
        { name: 'LOG_LEVEL', value: 'INFO' }
        { name: 'MICROSOFT_APP_ID', value: microsoftAppId }
        // Set via portal or Key Vault reference after Azure Bot registration
        { name: 'MICROSOFT_APP_PASSWORD', value: '' }
        // Secret via Key Vault reference — rotate secret in KV without redeploying app code
        { name: 'AZURE_CLIENT_SECRET', value: '@Microsoft.KeyVault(SecretUri=${keyVault.properties.vaultUri}secrets/fabric-sp-client-secret/)' }
      ]
    }
  }
}

var principalId = useUserAssignedIdentity ? identity.properties.principalId : functionApp.identity.principalId

resource kvSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, functionApp.id, 'KeyVaultSecretsUser')
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

output functionAppName string = functionApp.name
output functionAppHostname string = functionApp.properties.defaultHostName
output keyVaultUri string = keyVault.properties.vaultUri
output managedIdentityPrincipalId string = principalId
output managedIdentityClientId string = useUserAssignedIdentity ? identity.properties.clientId : ''
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output chatEndpoint string = 'https://${functionApp.properties.defaultHostName}/api/chat'
output teamsMessagesEndpoint string = 'https://${functionApp.properties.defaultHostName}/api/messages'
