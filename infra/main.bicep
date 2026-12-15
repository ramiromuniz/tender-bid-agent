// Azure resources for hourly tender ingestion. Deploy into an existing resource group:
//   az deployment group what-if -g rg-tenderbid-dev-uks -f infra/main.bicep -p dataReaderPrincipalId=<your user object id>
//   az deployment group create  -g rg-tenderbid-dev-uks -f infra/main.bicep -p dataReaderPrincipalId=<your user object id>
//
// No passwords or keys anywhere: the Function signs in to Storage with its managed identity,
// GitHub signs in with OIDC, and shared-key access on the storage account is switched off.

@description('Azure region for all resources.')
param location string = resourceGroup().location

@description('GitHub repo allowed to deploy, from its main branch only, as GitHub writes it in OIDC tokens: owner@ownerId/repo@repoId (ids from: gh api repos/<owner>/<repo>).')
param githubRepo string = 'ramiromuniz@73760479/tender-bid-agent@1494894064'

@description('Object id of a person who may read the saved tenders in the portal. Empty = nobody.')
param dataReaderPrincipalId string = ''

var suffix = 'tenderbid-dev-uks'
var tags = {
  project: 'tender-bid-agent'
  environment: 'dev'
  'managed-by': 'bicep'
}

// Built-in role ids (az role definition list --name "<role>")
var roles = {
  storageBlobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  storageTableDataContributor: '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
  monitoringMetricsPublisher: '3913510d-42f4-4e42-8a64-420c390055eb'
  websiteContributor: 'de139f84-1756-47ae-9be6-808fbbe84772'
}

// ---------------------------------------------------------------- logs

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${suffix}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: 1 } // cost guardrail: stop ingesting logs past 1 GB/day
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-${suffix}'
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
    DisableLocalAuth: true // only managed identities can send telemetry
  }
}

// ---------------------------------------------------------------- storage

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'sttenderbiddevuks' // 3-24 lowercase letters/digits, globally unique
  location: location
  tags: tags
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    accessTier: 'Hot'
    allowSharedKeyAccess: false // no account keys: identity-based access only
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

// raw/quarantine/state: our data (see src/tender_bid_agent/ingestion/blob_storage.py).
// app-package: where the Function's deployed code zip lives.
resource containers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for name in ['raw', 'quarantine', 'state', 'app-package']: {
    parent: blobService
    name: name
  }
]

// ---------------------------------------------------------------- function app

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: 'asp-${suffix}'
  location: location
  tags: tags
  kind: 'functionapp'
  sku: { name: 'FC1', tier: 'FlexConsumption' }
  properties: { reserved: true } // Linux
}

resource functionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: 'func-${suffix}'
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}app-package'
          authentication: { type: 'SystemAssignedIdentity' }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: 1 // one hourly job never needs more; also caps cost
        instanceMemoryMB: 512 // smallest size; the job is a few HTTP calls and small JSON files
      }
      runtime: { name: 'python', version: '3.12' }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      appSettings: [
        // Host storage (timer lock, internal state) via managed identity, no connection string
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING', value: 'Authorization=AAD' }
        // Read by our code to build the Blob stores
        { name: 'TENDERBID_STORAGE_ACCOUNT_URL', value: storage.properties.primaryEndpoints.blob }
      ]
    }
  }
}

// The Function's identity: full blob access (our data + host locks + code package),
// table access (host diagnostics), and permission to send telemetry.
resource funcBlobOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionApp.id, roles.storageBlobDataOwner)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataOwner)
    principalId: functionApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource funcTableContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionApp.id, roles.storageTableDataContributor)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageTableDataContributor)
    principalId: functionApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource funcMetricsPublisher 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appInsights.id, functionApp.id, roles.monitoringMetricsPublisher)
  scope: appInsights
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.monitoringMetricsPublisher)
    principalId: functionApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// ---------------------------------------------------------------- GitHub deploy identity (OIDC)

resource githubIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-tenderbid-github'
  location: location
  tags: tags
}

// Trust GitHub tokens for this repo's main branch only. Forks, other repos and other branches are refused.
resource githubFederation 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  parent: githubIdentity
  name: 'github-main'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: 'repo:${githubRepo}:ref:refs/heads/main'
    audiences: ['api://AzureADTokenExchange']
  }
}

// GitHub may update this Function App's code, and nothing else.
resource githubDeployer 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(functionApp.id, githubIdentity.id, roles.websiteContributor)
  scope: functionApp
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.websiteContributor)
    principalId: githubIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// ---------------------------------------------------------------- key vault (empty for now)

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'kv-${suffix}'
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true // access via role assignments, not vault access policies
    softDeleteRetentionInDays: 7 // shortest allowed: deleted vault names free up sooner in dev
  }
}

// ---------------------------------------------------------------- human access

// Lets a person browse the saved tenders in the portal (data access is separate from being Owner).
resource humanBlobReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(dataReaderPrincipalId)) {
  name: guid(storage.id, dataReaderPrincipalId, roles.storageBlobDataReader)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
    principalId: dataReaderPrincipalId
    principalType: 'User'
  }
}

// Values the GitHub deploy workflow needs (none are secrets).
output functionAppName string = functionApp.name
output githubClientId string = githubIdentity.properties.clientId
output tenantId string = subscription().tenantId
output subscriptionId string = subscription().subscriptionId
