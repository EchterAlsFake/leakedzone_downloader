import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

ApplicationWindow {
    id: win
    required property var backend
    visible: true
    width: 970; height: 720
    minimumWidth: 330; minimumHeight: 480
    title: "LeakedZone Downloader"
    color: "#121319"
    font.pixelSize: 14
    property bool compact: width < 610
    property bool tiny: width < 420
    property bool history: false
    property int gutter: compact ? 16 : 36
    readonly property color accent: "#ff8878"
    readonly property color dim: "#aaaaba"
    readonly property color stroke: "#32333f"
    readonly property color panel: "#1c1d26"
    palette.windowText: "#f6f5fa"
    palette.text: "#f6f5fa"
    palette.buttonText: "#f6f5fa"
    palette.window: panel
    palette.highlight: accent
    palette.highlightedText: "#27181e"
    palette.button: "#272833"
    palette.base: "#13141c"

    component Txt: Label {
        color: "#f7f6fb"; textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component Line: Rectangle {
        Layout.fillWidth: true; color: win.stroke; implicitHeight: 1
    }
    component Sheet: Popup {
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(540,win.width-24)
        modal: true; focus: true; padding: 18
        background: Rectangle { radius: 18; color: win.panel; border.color: "#3d3d4c" }
        Overlay.modal: Rectangle { color: "#a0000008" }
    }
    component Nav: ActionButton {
        property bool selected
        quiet: true
        ink: selected ? win.accent : win.dim
        font.pixelSize: win.compact ? 13 : 15
        leftPadding: 8; rightPadding: 8
        height: 49
        background: Item {
            Rectangle {
                height: 2; radius: 1; width: parent.width; anchors.bottom: parent.bottom
                color: parent.parent.ink; visible: parent.parent.selected || parent.parent.visualFocus
            }
        }
    }
    readonly property var updater: backend.updater
    Connections {
        target: win.updater
        function onAvailable() { updateSheet.open() }
    }
    function chooseFolder() {
        if (backend.ios) backend.chooseIOSFolder()
        else folderPicker.open()
    }
    function submit() {
        backend.submit(input.text)
    }
    Connections {
        target: win.backend
        function onMessage(value) { toastText.text=value; toast.open(); toastTimeout.restart() }
        function onAdded() { input.clear(); win.history=false; browse.close(); Qt.inputMethod.hide() }
        function onShowProfile() {
            Qt.inputMethod.hide()
            browse.kind="video"; browse.sort=""; browse.chosen=[]
            browse.open()
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillWidth: true; implicitHeight: win.compact ? 64 : 78
            color: "#18191f"
            RowLayout {
                anchors.centerIn: parent; width: Math.min(1050,parent.width - 2*win.gutter); spacing: 12
                Image { source: "logo.svg"; sourceSize.width: 96; sourceSize.height: 96; Layout.preferredWidth: 36; Layout.preferredHeight: 36 }
                Row {
                    spacing: 6
                    Txt { text: "LeakedZone"; font.bold: true; font.pixelSize: win.width < 360 ? 16 : win.compact ? 18 : 21; font.letterSpacing: -0.5 }
                    Txt { text: "Downloader"; color: win.dim; font.pixelSize: win.width < 360 ? 16 : win.compact ? 18 : 21; font.letterSpacing: -0.5 }
                }
                Item { Layout.fillWidth: true }
                ActionButton {
                    objectName: "settings"
                    glyph: "settings"; text: win.compact ? "" : "Settings"
                    hint: "Settings"; quiet: win.compact
                    onClicked: settings.open()
                }
            }
        }
        Line {}
        ColumnLayout {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 1050; Layout.maximumWidth: parent.width - 2*win.gutter
            Layout.fillHeight: true; spacing: 0
            Item { Layout.preferredHeight: win.compact ? 18 : 32 }
            GridLayout {
                Layout.fillWidth: true; columns: win.compact ? 1 : 2
                columnSpacing: 12; rowSpacing: 10
                Rectangle {
                    Layout.fillWidth: true; implicitHeight: win.compact ? 50 : 56
                    radius: 13; color: "#1e1f29"; border.color: input.activeFocus ? win.accent : "#393a48"
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 15; anchors.rightMargin: 6; spacing: 10
                        Image { source: "icons/link.svg"; sourceSize: Qt.size(20,20) }
                        TextField {
                            id: input; objectName: "url"
                            Layout.fillWidth: true; Layout.minimumWidth: 1; Layout.fillHeight: true
                            placeholderText: win.compact ? "Post or creator URL" : "Paste a LeakedZone post or creator URL"
                            placeholderTextColor: "#999aac"; color: "#f6f5fa"; font.pixelSize: 15
                            selectByMouse: true; padding: 0; background: null
                            inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoPredictiveText
                            onAccepted: win.submit()
                            Accessible.name: "LeakedZone post or creator URL"
                        }
                        ActionButton {
                            text: win.tiny ? "" : "Paste"; hint: "Paste URL"; glyph: "paste"
                            quiet: true; ink: win.dim
                            onClicked: { input.text=backend.paste(); input.forceActiveFocus() }
                        }
                    }
                }
                ActionButton {
                    objectName: "submit"
                    Layout.fillWidth: win.compact; Layout.preferredWidth: 138
                    Layout.preferredHeight: win.compact ? 46 : 56
                    glyph: "plus"; text: "Add link"; primary: true
                    onClicked: win.submit()
                }
            }
            Item { Layout.preferredHeight: win.compact ? 18 : 28 }
            Rectangle {
                color: win.panel; border.color: win.stroke; radius: 17
                Layout.fillWidth: true; Layout.fillHeight: true
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 1; spacing: 0
                    RowLayout {
                        Layout.fillWidth: true; Layout.leftMargin: win.compact ? 8 : 18; Layout.rightMargin: 12
                        Layout.preferredHeight: win.compact ? 54 : 62; Layout.fillHeight: false; spacing: win.compact ? 2 : 16
                        Nav {
                            objectName: "queueTab"
                            Layout.fillHeight: true; glyph: "queue"; text: "Queue  " + backend.queue.length
                            selected: !win.history; onClicked: win.history=false
                        }
                        Nav {
                            objectName: "historyTab"
                            Layout.fillHeight: true; glyph: "history"; text: "History"
                            selected: win.history; onClicked: win.history=true
                        }
                        Item { Layout.fillWidth: true }
                        ActionButton {
                            visible: !win.history && backend.queue.length>0
                            primary: !backend.running
                            text: win.compact ? (backend.running ? "Pause" : "Start") : backend.running ? "Pause queue" : "Start queue"
                            hint: backend.running ? "Pause after active downloads finish" : "Start queue"
                            glyph: win.tiny ? "" : backend.running ? "pause" : "start"
                            objectName: "run"
                            Layout.preferredHeight: 38
                            onClicked: backend.toggle()
                        }
                        ActionButton {
                            visible: win.history && backend.history.length>0
                            text: "Clear"; quiet: true; onClicked: confirm.open()
                        }
                    }
                    Line {}
                    Item {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        Column {
                            visible: list.count===0
                            anchors.centerIn: parent; width: parent.width-28; spacing: 9
                            Image {
                                anchors.horizontalCenter: parent.horizontalCenter
                                visible: parent.parent.height>180
                                source: "Empty.svg"
                                width: Math.min(230,parent.parent.height*0.52); height: width*0.688
                                sourceSize: Qt.size(500,344)
                            }
                            Txt {
                                width: parent.width; horizontalAlignment: Text.AlignHCenter
                                font.pixelSize: win.compact ? 19 : 23; font.bold: true; font.letterSpacing: -0.4
                                text: win.history ? "No downloads yet" : "Your queue is empty"
                            }
                            Txt {
                                color: win.dim; horizontalAlignment: Text.AlignHCenter
                                anchors.horizontalCenter: parent.horizontalCenter
                                width: Math.min(parent.width, 360); wrapMode: Text.WordWrap
                                font.pixelSize: win.compact ? 13 : 15; lineHeight: 1.25
                                text: win.history ? "Completed downloads will appear here." :
                                    "Add a post URL to download it, or a creator URL to choose photos, videos and shorts."
                            }
                        }
                        ListView {
                            id: list; anchors.fill: parent; clip: true
                            model: win.history ? backend.history : backend.queue
                            ScrollBar.vertical: ScrollBar {}
                            delegate: Item {
                                required property var modelData
                                width: ListView.view.width
                                height: current ? (win.compact ? 98 : 112) : win.compact ? 84 : 88
                                readonly property var transfer: win.history ? null : backend.transfers[modelData.url]
                                readonly property bool current: !!transfer
                                RowLayout {
                                    anchors.fill: parent; anchors.margins: win.compact ? 10 : 18; spacing: 12
                                    TypeIcon { kind: modelData.kind; visible: !win.tiny || !current }
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 5
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Txt {
                                                Layout.fillWidth: true; font.weight: Font.DemiBold
                                                text: modelData.title + "   ·   @" + modelData.handle
                                            }
                                            Txt {
                                                objectName: "downloadPercent"
                                                visible: current && !bar.indeterminate
                                                color: win.accent; font.bold: true
                                                text: Math.floor(100 * bar.value / bar.to) + "%"
                                            }
                                        }
                                        Txt {
                                            Layout.fillWidth: true; font.pixelSize: 12
                                            color: current ? win.accent : modelData.error ? "#ffad9d" : win.dim
                                            text: win.history ? modelData.detail : current ? transfer.label : modelData.error || "Waiting"
                                            fontSizeMode: current ? Text.HorizontalFit : Text.FixedSize
                                            minimumPixelSize: 10
                                            wrapMode: current ? Text.NoWrap : Text.WordWrap
                                            maximumLineCount: current ? 1 : 2
                                        }
                                        Txt {
                                            objectName: "downloadStats"
                                            Layout.fillWidth: true; Layout.minimumWidth: 0
                                            visible: !!text; color: win.dim; font.pixelSize: 13
                                            text: transfer?.stats || ""
                                        }
                                        ProgressBar {
                                            id: bar
                                            objectName: "downloadProgress"
                                            Layout.fillWidth: true; Layout.minimumWidth: 0
                                            visible: current
                                            indeterminate: !current || transfer.total === 0
                                            to: indeterminate ? 1 : transfer.total
                                            value: indeterminate ? 0 : transfer.done
                                            palette.dark: win.accent
                                            palette.midlight: "#404150"
                                            Accessible.name: current ? transfer.label + " " + transfer.stats : ""
                                        }
                                    }
                                    ActionButton {
                                        visible: win.history
                                        readonly property bool needsExport: backend.android && !modelData.path?.startsWith("content://")
                                        text: win.tiny ? "" : needsExport ? "Export" : "Open"
                                        hint: needsExport ? "Export file" : "Open file"
                                        glyph: needsExport ? "save" : "open"
                                        onClicked: {
                                            if(needsExport) {
                                                exportFile.localPath=modelData.path
                                                exportFile.selectedFile="file:///"+modelData.path.split("/").pop()
                                                exportFile.open()
                                            } else backend.openFile(modelData.path)
                                        }
                                    }
                                    ActionButton {
                                        visible: !win.history && !!modelData.error
                                        glyph: "retry"; hint: "Retry"; onClicked: backend.retry(modelData.url)
                                    }
                                    ActionButton {
                                        visible: !win.history; quiet: true; glyph: "close"
                                        Layout.preferredHeight: 48; Layout.preferredWidth: 48
                                        hint: current ? "Cancel" : "Remove"; ink: win.dim
                                        onClicked: backend.remove(modelData.url)
                                    }
                                }
                                Rectangle { width: parent.width; y: parent.height-1; height: 1; color: win.stroke }
                            }
                        }
                    }
                    Line {}
                    RowLayout {
                        Layout.fillWidth: true; Layout.preferredHeight: 58
                        Layout.leftMargin: 12; Layout.rightMargin: 14; spacing: 6
                        ActionButton {
                            quiet: true; glyph: "folder"; hint: "Download folder"
                            onClicked: win.chooseFolder()
                        }
                        Txt {
                            Layout.fillWidth: true; text: backend.folder
                            elide: Text.ElideMiddle; color: win.dim; font.pixelSize: 13
                        }
                        ActionButton {
                            Layout.preferredHeight: 36
                            text: backend.mp4 ? "MP4" : "MPEG-TS"; glyph: "down"; hint: "Output format"
                            display: AbstractButton.TextBesideIcon
                            onClicked: settings.open()
                        }
                    }
                }
            }
            Txt {
                Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 15; Layout.bottomMargin: 15
                text: "Only download media you have permission to save."
                color: "#9696a7"; font.pixelSize: win.tiny ? 11 : 12
            }
        }
    }

    FolderDialog { id: folderPicker; onAccepted: backend.setFolder(selectedFolder) }
    FileDialog {
        id: exportFile; property string localPath
        fileMode: FileDialog.SaveFile
        onAccepted: backend.exportFile(localPath,selectedFile)
    }
    Sheet {
        id: settings
        height: Math.min(win.height - 24, settingsBody.implicitHeight + 156)
        onOpened: settingsScroll.contentY = 0
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                Txt { text: "Settings"; font.pixelSize: 22; font.bold: true; Layout.fillWidth: true }
                ActionButton { glyph: "close"; hint: "Close"; quiet: true; onClicked: settings.close() }
            }
            Flickable {
                id: settingsScroll
                Layout.fillWidth: true; Layout.fillHeight: true
                clip: true; contentHeight: settingsBody.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                ColumnLayout {
                    id: settingsBody
                    width: settingsScroll.width - 8
                    spacing: 10
                    Txt { text: "Concurrent downloads"; font.bold: true }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Repeater {
                            model: backend.maxConcurrency
                            ActionButton {
                                required property int index
                                objectName: "concurrency" + (index + 1)
                                Layout.fillWidth: true; Layout.preferredHeight: 48
                                text: String(index + 1)
                                primary: backend.concurrency === index + 1
                                Accessible.role: Accessible.RadioButton
                                Accessible.checked: primary
                                Accessible.name: text + (index === 0 ? " download" : " downloads") + " at a time"
                                onClicked: backend.setConcurrency(index + 1)
                            }
                        }
                    }
                    Txt {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; color: win.dim
                        text: "Lowering the limit lets active downloads finish."
                    }
                    Line {}
                    Txt { text: "Save files to"; font.bold: true }
                    RowLayout {
                        Txt {
                            Layout.fillWidth: true; color: win.dim; wrapMode: Text.WrapAnywhere
                            text: backend.folder; maximumLineCount: 3
                        }
                        ActionButton { objectName: "changeFolder"; text: "Change"; onClicked: win.chooseFolder() }
                    }
                    RowLayout {
                        visible: backend.customFolder || !backend.mobile
                        ActionButton { visible: !backend.mobile; text: "Open folder"; quiet: true; onClicked: backend.openFile("") }
                        ActionButton { visible: backend.customFolder; text: "Use default"; quiet: true; onClicked: backend.resetFolder() }
                    }
                    Line {}
                    Txt { text: "Videos and shorts"; font.bold:true }
                    RowLayout {
                        ActionButton { Layout.fillWidth: true; text: "MP4"; enabled: backend.hasFFmpeg; primary: backend.mp4; onClicked: backend.setMp4(true) }
                        ActionButton { Layout.fillWidth: true; text: "MPEG-TS"; primary: !backend.mp4; onClicked: backend.setMp4(false) }
                    }
                    Txt {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; color: win.dim
                        text: !backend.hasFFmpeg ? "Install FFmpeg and restart to enable tagged MP4 output." :
                              backend.mp4 ? "FFmpeg adds the title, creator and post URL without re-encoding." : "Save the original transport stream without tags."
                    }
                    Txt { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: win.dim; text: "Photos keep their original format. Changes apply to the next download." }
                }
            }
            RowLayout {
                ActionButton {
                    objectName: "updates"
                    text: "Updates"; onClicked: { settings.close(); updateSheet.open() }
                }
                Item { Layout.fillWidth: true }
                ActionButton { primary:true; text:"Done"; onClicked: settings.close() }
            }
        }
    }
    Sheet {
        id: updateSheet
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                Txt { Layout.fillWidth:true; text:"App updates"; font.bold:true; font.pixelSize:20 }
                ActionButton { glyph:"close"; quiet:true; hint:"Close"; onClicked:updateSheet.close() }
            }
            Txt { text:"Stable  ·  " + updater.current; color:win.dim }
            CheckBox {
                objectName:"automaticChecks"
                text:"Check at startup"
                checked:backend.autoUpdates
                implicitHeight:48
                onClicked:backend.setAutoUpdates(checked)
            }
            Txt {
                Layout.fillWidth:true; wrapMode:Text.WordWrap; color:win.dim
                text:"Checks contact leakedzone.echteralsfake.me without sending your post links."
            }
            Txt {
                Layout.fillWidth:true; wrapMode:Text.WordWrap; visible:!!text
                text:updater.message; color:win.accent
            }
            Flickable {
                id: releaseNotes
                Layout.fillWidth: true; visible: !!updater.notes
                Layout.preferredHeight: Math.min(contentHeight, Math.max(56, win.height - 410))
                clip: true; contentHeight: notesText.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                Txt {
                    id: notesText
                    width: releaseNotes.width - 12
                    text: updater.notes; wrapMode: Text.Wrap; color: win.dim
                    elide: Text.ElideNone
                    onTextChanged: releaseNotes.contentY = 0
                }
            }
            ActionButton {
                Layout.fillWidth:true; Layout.preferredHeight:48; primary:!updater.busy
                objectName:"checkUpdates"
                text:updater.busy ? "Cancel" : !updater.offered ? "Check for updates" :
                     updater.manual ? "Open downloads" : "Install update"
                onClicked: {
                    if (updater.busy) updater.cancel()
                    else if (updater.offered) updater.install()
                    else updater.check()
                }
            }
        }
    }
    Sheet {
        id: confirm
        contentItem: ColumnLayout {
            spacing: 15
            Txt { text: "Clear history?"; font.pixelSize: 20; font.bold: true }
            Txt { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "Downloaded files will stay on your device."; color: win.dim }
            RowLayout {
                Item { Layout.fillWidth:true }
                ActionButton { text: "Cancel"; onClicked: confirm.close() }
                ActionButton { text:"Clear"; primary:true; onClicked: { backend.clearHistory(); confirm.close() } }
            }
        }
    }
    Sheet {
        id: browse
        property string kind: "video"
        property string sort: ""
        property var chosen: []
        height: Math.min(win.height-44,660)
        onClosed: backend.stopBrowse()
        function refresh() { chosen=[]; backend.listPosts(kind,sort,false) }
        contentItem: ColumnLayout {
            spacing: 10
            RowLayout {
                Txt { Layout.fillWidth: true; text: "@"+backend.handle; font.bold:true; font.pixelSize:20 }
                ActionButton { glyph:"close"; quiet:true; hint:"Close"; onClicked: browse.close() }
            }
            RowLayout {
                Repeater {
                    model: ["video","photo","short"]
                    ActionButton {
                        required property string modelData
                        Layout.fillWidth: true; leftPadding: 6; rightPadding: 6
                        primary: browse.kind===modelData
                        text: modelData.charAt(0).toUpperCase()+modelData.slice(1)+"s"
                        onClicked: { browse.kind=modelData; browse.refresh() }
                    }
                }
            }
            RowLayout {
                ActionButton {
                    text: browse.chosen.length===backend.posts.length && backend.posts.length ? "Deselect" : "Select all"
                    enabled: backend.posts.length>0; quiet:true; ink: win.accent
                    onClicked: browse.chosen=browse.chosen.length===backend.posts.length ? [] : backend.posts.map(p=>p.url)
                }
                Item { Layout.fillWidth: true }
                ActionButton {
                    text: browse.sort==="" ? "Recent" : "Most views"; quiet:true; glyph:"down"
                    onClicked: { browse.sort=browse.sort===""?"views":""; browse.refresh() }
                }
            }
            Line {}
            ListView {
                Layout.fillHeight: true; Layout.fillWidth: true; clip:true; model: backend.posts
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    required property var modelData
                    property bool selected: browse.chosen.indexOf(modelData.url)>=0
                    width: ListView.view.width; height: 62
                    background: Rectangle { color: parent.selected ? "#382831" : parent.hovered ? "#282936" : "transparent"; radius: 9 }
                    contentItem: RowLayout {
                        TypeIcon { kind: browse.kind }
                        ColumnLayout {
                            Layout.fillWidth:true; spacing: 2
                            Txt { text: modelData.title; font.bold:true }
                            Txt { visible: !!text; text: modelData.detail; color: win.dim; font.pixelSize: 12 }
                        }
                        Rectangle {
                            width:22; height:22; radius:6; border.color: selected ? win.accent : win.dim
                            color: selected ? win.accent : "transparent"
                            Txt { anchors.centerIn: parent; text: selected ? "✓" : ""; color: win.color; font.bold:true }
                        }
                    }
                    onClicked: browse.chosen = selected ? browse.chosen.filter(x=>x!==modelData.url) : browse.chosen.concat([modelData.url])
                }
                footer: ActionButton {
                    width: ListView.view.width; text: "Load more"; visible: backend.more && !backend.busy && !backend.error
                    height: visible ? 44 : 0
                    onClicked: backend.listPosts(browse.kind,browse.sort,true)
                }
                Txt {
                    anchors.centerIn: parent; width: parent.width; horizontalAlignment: Text.AlignHCenter
                    visible: !backend.posts.length && !backend.busy && !backend.error
                    text: "No "+browse.kind+"s yet."; color: win.dim
                }
            }
            BusyIndicator { running: backend.busy; visible: running; Layout.alignment: Qt.AlignHCenter }
            Txt { Layout.fillWidth:true; visible: !!text; text: backend.error; color: win.accent; wrapMode: Text.WordWrap }
            ActionButton {
                text:"Add selected (" + browse.chosen.length + ")"; primary:true
                Layout.fillWidth:true; enabled: browse.chosen.length>0
                onClicked: backend.selectPosts(browse.chosen)
            }
        }
    }
    Popup {
        id: toast; parent: Overlay.overlay; modal:false; focus:false
        width: Math.min(win.width-36,Math.max(260,toastText.implicitWidth+34))
        x: (parent.width-width)/2; y: parent.height-height-28
        background: Rectangle { color:"#363747"; radius:12; border.color:"#505064" }
        contentItem: Txt { id:toastText; horizontalAlignment:Text.AlignHCenter; wrapMode:Text.WrapAnywhere }
        Timer { id:toastTimeout; interval:4200; onTriggered: toast.close() }
    }
}
