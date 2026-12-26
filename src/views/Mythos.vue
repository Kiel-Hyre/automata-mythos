<template>
  <div class="page">
    <header class="bar">
      <img
        :src="require('@/assets/logo - mythosv2.png')"
        class="logo"
        alt="Mythos"
      />
      <v-menu v-for="menu in menus" :key="menu.name" offset-y>
        <template #activator="{ on, attrs }">
          <v-btn text class="menu-button" v-bind="attrs" v-on="on">
            {{ menu.name }}
          </v-btn>
        </template>
        <v-list dense min-width="200">
          <v-list-item
            v-for="item in menu.items"
            :key="item.name"
            @click="item.action"
          >
            <v-list-item-title v-text="item.name" />
            <span v-if="item.shortcut" class="shortcut" v-text="item.shortcut" />
          </v-list-item>
        </v-list>
      </v-menu>
      <v-spacer />
      <v-btn
        text
        class="menu-button"
        title="Tidy the spacing (Shift+Alt+F)"
        :loading="formatting"
        @click="format"
      >
        Format
      </v-btn>
      <v-btn
        v-if="running"
        key="stop"
        class="run"
        color="error"
        depressed
        light
        @click="stop"
      >
        <v-icon left size="12">fa-stop</v-icon>Stop
      </v-btn>
      <v-btn
        v-else
        key="run"
        class="run"
        color="primary"
        depressed
        light
        title="Compile and run (Ctrl+Enter)"
        :loading="compiling"
        @click="execute"
      >
        <v-icon left size="12">fa-play</v-icon>Run
      </v-btn>
    </header>

    <main class="panes">
      <section class="pane" aria-label="Editor">
        <div class="pane-bar px-4">
          <span class="text-truncate" v-text="filenameWithType" />
          <span
            v-if="hasChanges"
            class="unsaved"
            title="Not saved yet (Ctrl+S)"
            role="img"
            aria-label="Not saved yet"
          />
          <v-spacer />
          <span class="position">
            Ln {{ cursor.line }}, Col {{ cursor.column }}
          </span>
        </div>
        <div class="pane-body">
          <codemirror
            ref="codemirror"
            v-model="code"
            :options="cmOptions"
            @cursorActivity="showCursor"
            @inputRead="suggestWhileTyping"
          />
        </div>
      </section>

      <section class="pane" aria-label="Results">
        <v-tabs
          v-model="tab"
          class="pane-tabs"
          height="40"
          background-color="transparent"
        >
          <v-tab>Terminal</v-tab>
          <v-tab>
            Problems
            <span
              v-if="problems.length"
              class="count"
              :class="errors.length ? 'count-error' : 'count-warning'"
              v-text="problems.length"
            />
          </v-tab>
          <v-tab>Tokens</v-tab>
          <v-tab>WebAssembly</v-tab>
        </v-tabs>
        <div class="pane-body">
          <terminal
            v-show="tab === 0"
            ref="terminal"
            :lines="lines"
            :status="status"
            @answer="answer"
            @locate="locate"
          />

          <div v-if="tab === 1" class="scroll">
            <p v-if="!problems.length" class="empty">No problems found.</p>
            <button
              v-for="(problem, index) in problems"
              :key="index"
              type="button"
              class="problem"
              @click="locate(problem)"
            >
              <v-icon
                size="14"
                :color="problem.code === 'warning' ? 'warning' : 'error'"
                :aria-label="problem.code === 'warning' ? 'Warning' : 'Error'"
              >
                {{
                  problem.code === "warning"
                    ? "fa-exclamation-triangle"
                    : "fa-times-circle"
                }}
              </v-icon>
              <span class="problem-text" v-text="problem.message" />
              <span v-if="problem.line" class="position">
                Ln {{ problem.line }}, Col {{ problem.char_line }}
              </span>
            </button>
          </div>

          <div v-if="tab === 2" class="scroll">
            <p v-if="!tokens.length" class="empty">
              Run your myth to see the tokens the lexer finds in it.
            </p>
            <table v-else class="tokens">
              <thead>
                <tr>
                  <th>Line</th>
                  <th>Text</th>
                  <th>Token</th>
                  <th>Meaning</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(token, index) in tokens"
                  :key="index"
                  @click="locate({ ...token, line: token.lineno })"
                >
                  <td v-text="token.lineno" />
                  <td class="code" v-text="token.value" />
                  <td class="code" v-text="token.type" />
                  <td v-text="token.description" />
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="tab === 3" class="scroll" tabindex="0">
            <p v-if="!wat" class="empty">
              Run a myth without errors to see the WebAssembly it becomes.
            </p>
            <pre v-else class="code px-4 py-3" v-text="wat" />
          </div>
        </div>
      </section>
    </main>

    <input
      ref="fileUpload"
      type="file"
      accept=".myth"
      class="d-none"
      @change="uploadFile"
    />
    <v-snackbar v-model="showNotice" timeout="2000">{{ notice }}</v-snackbar>
    <v-dialog v-model="showDownload" width="420">
      <v-card>
        <v-form @submit.prevent="download">
          <v-card-title>Download</v-card-title>
          <v-card-text>
            <v-text-field
              v-if="showDownload"
              v-model="downloadFileName"
              autofocus
              filled
              hide-details
              label="File name"
              suffix=".myth"
            />
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn text class="text-none" @click="showDownload = false">
              Cancel
            </v-btn>
            <v-btn
              type="submit"
              color="primary"
              class="text-none"
              depressed
              light
            >
              Download
            </v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>
  </div>
</template>

<script src="./Mythos.js" />

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
}

/* The bar at the top */
.bar {
  display: flex;
  align-items: center;
  gap: 4px;
  height: 52px;
  padding: 0 12px;
}
.logo {
  width: 118px;
  margin-right: 8px;
}
.menu-button,
.run {
  letter-spacing: normal;
  text-transform: none;
}
.menu-button {
  padding: 0 10px !important;
  min-width: 0 !important;
}
.run {
  width: 84px;
  margin-left: 4px;
  font-weight: bold;
}
.shortcut {
  margin-left: 24px;
  color: #b0b0b0;
  font-size: 0.8125rem;
}

/* The editor and the results next to it */
.panes {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}
.pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  border-top: 1px solid #3c3c3c;
}
.pane + .pane {
  border-left: 1px solid #3c3c3c;
}
.pane-bar {
  display: flex;
  align-items: center;
  flex: 0 0 40px;
  font-size: 0.875rem;
}
.pane-tabs {
  flex: 0 0 40px;
}
.pane-tabs .v-tab {
  min-width: 0;
  padding: 0 14px;
  letter-spacing: normal;
  text-transform: none;
}
.pane-body {
  flex: 1;
  min-height: 0;
  border-top: 1px solid #3c3c3c;
}
.position {
  flex: none;
  color: #b0b0b0;
  font-size: 0.8125rem;
}
.unsaved {
  flex: none;
  width: 8px;
  height: 8px;
  margin-left: 8px;
  border-radius: 50%;
  background: #ffb74d;
}
.count {
  min-width: 20px;
  margin-left: 8px;
  padding: 0 6px;
  border-radius: 10px;
  color: #1e1e1e;
  font-size: 0.75rem;
  line-height: 20px;
}
.count-error {
  background: #ff8a80;
}
.count-warning {
  background: #ffd54f;
}

/* What the tabs show */
.scroll {
  height: 100%;
  overflow: auto;
}
.empty {
  padding: 14px 16px;
  color: #b0b0b0;
  font-size: 0.875rem;
}
.code {
  font-family: "Fira Mono", monospace;
  font-size: 0.8125rem;
}
.problem {
  display: flex;
  align-items: baseline;
  gap: 12px;
  width: 100%;
  padding: 10px 16px;
  border-bottom: 1px solid #333;
  font-size: 0.875rem;
  text-align: left;
}
.problem-text {
  flex: 1;
}
.problem:hover,
.tokens tbody tr:hover {
  background: #2c2c2c;
}
.tokens {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.8125rem;
}
.tokens th {
  position: sticky;
  top: 0;
  background: #252525;
  color: #b0b0b0;
  font-weight: 500;
}
.tokens th,
.tokens td {
  padding: 6px 16px;
  text-align: left;
}
.tokens tbody tr {
  cursor: pointer;
}

@media (max-width: 800px) {
  .panes {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(0, 1fr) minmax(0, 1fr);
  }
  .pane + .pane {
    border-left: 0;
  }
}
@media (max-width: 480px) {
  .bar {
    gap: 0;
    padding: 0 8px;
  }
  .logo {
    width: 84px;
    margin-right: 0;
  }
  .menu-button {
    padding: 0 8px !important;
  }
  .run {
    width: 76px;
  }
}
</style>
