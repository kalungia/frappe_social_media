<script setup>
import AdminLayout from '@/Layouts/Admin.vue'
import { computed, ref } from 'vue'
import { Head } from '@inertiajs/vue3'
import SidebarContent from '@/Layouts/Child/SidebarContent.vue'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Panel from '@/Components/Surface/Panel.vue'
import MenuGroupBody from '@/Components/Sidebar/MenuGroupBody.vue'
import MenuItem from '@/Components/Sidebar/MenuItem.vue'
import Table from '@/Components/DataDisplay/Table.vue'
import TableRow from '@/Components/DataDisplay/TableRow.vue'
import TableCell from '@/Components/DataDisplay/TableCell.vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import ClipboardButton from '@/Components/Util/ClipboardButton.vue'
import CheckBadge from '@/Icons/CheckBadge.vue'
import Package from '@/Icons/Package.vue'
import ServerStack from '@/Icons/ServerStack.vue'

defineOptions({ layout: AdminLayout })

const props = defineProps({
  health: Object,
  tech: Object
})

const pageTitle = 'Status'

const menuItems = [
  { key: 'health', label: 'Health', icon: CheckBadge },
  { key: 'versions', label: 'Versions', icon: Package },
  { key: 'drivers', label: 'Server & drivers', icon: ServerStack }
]

const tab = ref('health')

const yesNo = (value) => (value ? 'Yes' : 'No')

const ai = computed(() => props.health.ai || {})

const aiStatus = computed(() => {
  if (!ai.value.available) return 'Not available (this Frappe has no Flow)'
  if (!ai.value.enabled) return 'Off'
  return ai.value.model ? `On (${ai.value.model})` : 'On'
})

const flowServerStatus = computed(() =>
  ai.value.server === null || ai.value.server === undefined
    ? 'Unknown'
    : ai.value.server
      ? 'Running'
      : 'Not running'
)

const getBody = () => {
  const { health, tech } = props
  let body = `## Describe your issue\n\n--- \n`

  body += `## Health\n\n`
  body += `**Environment**: ${health.env} \n`
  body += `**Debug mode**: ${health.debug ? 'Enabled' : 'Disabled'} \n`
  body += `**Background workers**: ${health.workers} \n`
  body += `**Redis queue**: ${health.redis_queue ? 'Reachable' : 'Unreachable'} \n`
  body += `**Scheduler**: ${health.scheduler.enabled ? 'Enabled' : 'Disabled'}, ${health.scheduler.message} \n`
  body += `**Realtime (Socket.IO)**: ${health.socketio ? 'Running' : 'Not running'} \n`
  body += `**AI (Frappe Flow)**: ${aiStatus.value} \n`
  if (ai.value.available) body += `**Flow server**: ${flowServerStatus.value} \n`

  body += `\n## Versions\n\n`
  body += `**Frappe Social Media**: ${tech.versions.app} \n`
  body += `**Frappe**: ${tech.versions.frappe} \n`
  body += `**Python**: ${tech.versions.python} \n`
  if (tech.versions.mariadb) body += `**MariaDB**: ${tech.versions.mariadb} \n`
  if (tech.versions.node) body += `**Node**: ${tech.versions.node} \n`

  body += `\n## Server & drivers\n\n`
  body += `**Bench path**: ${tech.bench_path} \n`
  body += `**File storage**: ${tech.file_storage} \n`
  body += `**Logs**: ${tech.log_path} \n`
  body += `**Cache**: ${tech.cache} \n`
  body += `**FFmpeg**: ${tech.ffmpeg_status} \n`
  body += `**User agent**: ${tech.user_agent} \n`

  return body
}

const infoBody = computed(() => getBody())
</script>
<template>
  <Head :title="pageTitle" />

  <PageHeader :title="pageTitle">
    <ClipboardButton
      component="TertiaryButton"
      component-size="sm"
      :copy-text="infoBody"
      success-message="System status information copied to clipboard"
      error-message="Error copying status information to clipboard"
    />
  </PageHeader>

  <SidebarContent>
    <template #sidebar>
      <MenuGroupBody class="mt-xs">
        <MenuItem
          v-for="item in menuItems"
          :key="item.key"
          :active="tab === item.key"
          role="tab"
          :aria-selected="tab === item.key ? 'true' : 'false'"
          @click="tab = item.key"
        >
          <template #icon>
            <component :is="item.icon" />
          </template>
          {{ item.label }}
        </MenuItem>
      </MenuGroupBody>
    </template>

    <Panel v-if="tab === 'health'">
      <template #title>Health</template>

      <Table>
        <template #body>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="health.env === 'production' ? 'success' : 'warning'">Environment</Badge>
            </TableCell>
            <TableCell>{{ health.env === 'production' ? 'Production' : 'Developer mode' }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="health.debug ? 'warning' : 'success'">Debug mode</Badge>
            </TableCell>
            <TableCell>{{ health.debug ? 'Enabled' : 'Disabled' }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="health.workers ? 'success' : 'error'">Background workers</Badge>
            </TableCell>
            <TableCell>
              <span class="block">{{ health.workers ? `${health.workers} active` : 'None running' }}</span>
              <span v-if="!health.workers">
                Posts are published by background workers. Run
                <span class="font-medium">bench start</span> in development, or set up workers with
                <span class="font-medium">bench setup supervisor</span> in production.
              </span>
            </TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="health.redis_queue ? 'success' : 'error'">Redis queue</Badge>
            </TableCell>
            <TableCell>
              <span v-if="health.redis_queue">Reachable</span>
              <span v-else>
                <span class="block">Unreachable</span>
                Check that the queue Redis is running and that
                <span class="font-medium">redis_queue</span> is set in common_site_config.json.
              </span>
            </TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="health.scheduler.variant">Scheduler</Badge>
            </TableCell>
            <TableCell>
              <span class="block">{{ health.scheduler.enabled ? 'Enabled' : 'Disabled' }}</span>
              <span class="block">{{ health.scheduler.message }}</span>
              <span v-if="!health.scheduler.enabled">
                Scheduled posts go out only while it runs. Turn it on with
                <span class="font-medium">bench --site {{ health.site }} enable-scheduler</span>.
              </span>
            </TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="health.socketio ? 'success' : 'warning'">Realtime (Socket.IO)</Badge>
            </TableCell>
            <TableCell>
              <span class="block">{{ health.socketio ? 'Running' : 'Not running' }}</span>
              <span v-if="!health.socketio">Live updates (chat replies, job progress) need it.</span>
            </TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell>
              <Badge :variant="ai.enabled ? 'success' : 'neutral'">AI (Frappe Flow)</Badge>
            </TableCell>
            <TableCell>{{ aiStatus }}</TableCell>
          </TableRow>
          <TableRow v-if="ai.available" :hoverable="true">
            <TableCell>
              <Badge :variant="ai.server ? 'success' : ai.enabled ? 'error' : 'neutral'">Flow server</Badge>
            </TableCell>
            <TableCell>{{ flowServerStatus }}</TableCell>
          </TableRow>
        </template>
      </Table>
    </Panel>

    <Panel v-if="tab === 'versions'">
      <template #title>Versions</template>

      <Table>
        <template #body>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">Frappe Social Media</TableCell>
            <TableCell>{{ tech.versions.app }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">Frappe</TableCell>
            <TableCell>{{ tech.versions.frappe }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">Python</TableCell>
            <TableCell>{{ tech.versions.python }}</TableCell>
          </TableRow>
          <TableRow v-if="tech.versions.mariadb" :hoverable="true">
            <TableCell class="font-medium">MariaDB</TableCell>
            <TableCell>{{ tech.versions.mariadb }}</TableCell>
          </TableRow>
          <TableRow v-if="tech.versions.node" :hoverable="true">
            <TableCell class="font-medium">Node</TableCell>
            <TableCell>{{ tech.versions.node }}</TableCell>
          </TableRow>
        </template>
      </Table>
    </Panel>

    <Panel v-if="tab === 'drivers'">
      <template #title>Server & drivers</template>

      <Table>
        <template #body>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">Bench path</TableCell>
            <TableCell>{{ tech.bench_path }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">File storage</TableCell>
            <TableCell>{{ tech.file_storage }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">Logs</TableCell>
            <TableCell>{{ tech.log_path }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">Cache</TableCell>
            <TableCell>{{ tech.cache }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">FFmpeg</TableCell>
            <TableCell>{{ tech.ffmpeg_status }}</TableCell>
          </TableRow>
          <TableRow :hoverable="true">
            <TableCell class="font-medium">User agent</TableCell>
            <TableCell>{{ tech.user_agent }}</TableCell>
          </TableRow>
        </template>
      </Table>
    </Panel>
  </SidebarContent>
</template>
