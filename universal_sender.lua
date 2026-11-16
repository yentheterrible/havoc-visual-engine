--[[
HAVOC VISUAL ENGINE / v3
Local Roblox-to-Python character projection bridge.

Requirements: Potassium WebSocket.connect and a running 'py main.py'.
Only use client-side visualizations in experiences where you have permission.
This script does not change Roblox materials, require game asset edits, or
attempt to exclude any visual from video capture software.

Stop manually: getgenv().HavocBridgeStop()
Re-executing replaces the last Havoc sender automatically.
]]
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")
local HttpService = game:GetService("HttpService")
local LocalPlayer = Players.LocalPlayer
local ENDPOINT = "ws://127.0.0.1:8765"
local SEND_HZ = 30                    -- full-body geometry is more expensive than boxes
local MAX_PLAYERS = 24               -- adjustable Python render limit is separate
local MAX_ACCESSORIES = 4            -- silhouettes include up to four accessory handles
local MAX_SHAPES = 22

-- Standard executor WebSocket variants. Not all executors implement sockets;
-- failure is explicit instead of claiming universal compatibility.
local socketApi = WebSocket or Websocket or websocket or (syn and syn.websocket)
local connect = socketApi and (socketApi.connect or socketApi.Connect)
assert(type(connect) == "function", "This executor does not expose a compatible WebSocket connection API")
local env = (type(getgenv) == "function" and getgenv()) or _G
if type(env.HavocBridgeStop) == "function" then
    pcall(env.HavocBridgeStop)
end
-- Also stop versions of the earlier demo if still active.
if type(env.LocalOverlayBridgeStop) == "function" then
    pcall(env.LocalOverlayBridgeStop)
end

local okConnect, socket = pcall(connect, ENDPOINT)
if not okConnect or not socket then
    okConnect, socket = pcall(connect, socketApi, ENDPOINT)
end
assert(okConnect and socket, "Failed to connect to the local Python WebSocket: " .. tostring(socket))
local sendSocket = socket.Send or socket.send
local closeSocket = socket.Close or socket.close
assert(type(sendSocket) == "function", "This executor's WebSocket socket lacks Send/send")
local running, focused = true, true
local connections = {}
local elapsed = 0

local function send(payload)
    local ok, err = pcall(function()
        local encoded = HttpService:JSONEncode(payload)
        local okMethod, reason = pcall(sendSocket, socket, encoded)
        if not okMethod then
            local okFunction, reason2 = pcall(sendSocket, encoded)
            if not okFunction then error(tostring(reason2 or reason)) end
        end
    end)
    if not ok then
        warn("[HAVOC] Local WebSocket send failed:", err)
    end
    return ok
end

local function clear()
    local camera = workspace.CurrentCamera
    local size = camera and camera.ViewportSize or Vector2.new(1920, 1080)
    send({type="players", viewport={w=size.X, h=size.Y}, players={}})
end

local function stop()
    if not running then return end
    running = false
    clear()
    for _, connection in ipairs(connections) do
        pcall(function() connection:Disconnect() end)
    end
    if closeSocket then
        local okClose = pcall(closeSocket, socket)
        if not okClose then pcall(closeSocket) end
    end
end
env.HavocBridgeStop = stop
env.LocalOverlayBridgeStop = stop

-- Preallocated 3D box corners. 'hull' below produces actual projected part
-- outlines rather than thick bone lines or large rectangles per limb.
local CORNERS = {
    Vector3.new(-.5,-.5,-.5), Vector3.new(-.5,-.5,.5),
    Vector3.new(-.5,.5,-.5), Vector3.new(-.5,.5,.5),
    Vector3.new(.5,-.5,-.5), Vector3.new(.5,-.5,.5),
    Vector3.new(.5,.5,-.5), Vector3.new(.5,.5,.5),
}
local R15_PARTS = {
    "Head", "UpperTorso", "LowerTorso",
    "LeftUpperArm", "LeftLowerArm", "LeftHand",
    "RightUpperArm", "RightLowerArm", "RightHand",
    "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
    "RightUpperLeg", "RightLowerLeg", "RightFoot",
}
local R6_PARTS = {"Head", "Torso", "Left Arm", "Right Arm", "Left Leg", "Right Leg"}
local R15_LINKS = {
    {"Head", "UpperTorso"}, {"UpperTorso", "LowerTorso"},
    {"UpperTorso", "LeftUpperArm"}, {"LeftUpperArm", "LeftLowerArm"}, {"LeftLowerArm", "LeftHand"},
    {"UpperTorso", "RightUpperArm"}, {"RightUpperArm", "RightLowerArm"}, {"RightLowerArm", "RightHand"},
    {"LowerTorso", "LeftUpperLeg"}, {"LeftUpperLeg", "LeftLowerLeg"}, {"LeftLowerLeg", "LeftFoot"},
    {"LowerTorso", "RightUpperLeg"}, {"RightUpperLeg", "RightLowerLeg"}, {"RightLowerLeg", "RightFoot"},
}
local R6_LINKS = {
    {"Head", "Torso"}, {"Torso", "Left Arm"}, {"Torso", "Right Arm"},
    {"Torso", "Left Leg"}, {"Torso", "Right Leg"},
}

local function cross(o, a, b)
    return (a[1]-o[1])*(b[2]-o[2]) - (a[2]-o[2])*(b[1]-o[1])
end

local function convexHull(points)
    if #points < 3 then return nil end
    table.sort(points, function(a, b)
        if a[1] == b[1] then return a[2] < b[2] end
        return a[1] < b[1]
    end)
    local lower, upper = {}, {}
    for _, p in ipairs(points) do
        while #lower >= 2 and cross(lower[#lower-1], lower[#lower], p) <= 0 do
            table.remove(lower)
        end
        lower[#lower+1] = p
    end
    for i = #points, 1, -1 do
        local p = points[i]
        while #upper >= 2 and cross(upper[#upper-1], upper[#upper], p) <= 0 do
            table.remove(upper)
        end
        upper[#upper+1] = p
    end
    table.remove(lower)
    table.remove(upper)
    for _, p in ipairs(upper) do lower[#lower+1] = p end
    return #lower >= 3 and lower or nil
end

local function projectPart(camera, part)
    local cf, size = part.CFrame, part.Size
    local points = {}
    for _, corner in ipairs(CORNERS) do
        local world = cf:PointToWorldSpace(Vector3.new(
            corner.X * size.X, corner.Y * size.Y, corner.Z * size.Z
        ))
        local v = camera:WorldToViewportPoint(world)
        if v.Z <= 0.08 then return nil end -- avoid near-plane projection spikes
        points[#points+1] = {math.floor(v.X+.5), math.floor(v.Y+.5)}
    end
    return convexHull(points)
end

local function projectRect(camera, character)
    local cf, size = character:GetBoundingBox()
    local x1, y1 = math.huge, math.huge
    local x2, y2 = -math.huge, -math.huge
    for _, corner in ipairs(CORNERS) do
        local world = cf:PointToWorldSpace(Vector3.new(
            corner.X * size.X, corner.Y * size.Y, corner.Z * size.Z
        ))
        local v = camera:WorldToViewportPoint(world)
        if v.Z <= 0.08 then return nil end
        x1, y1 = math.min(x1,v.X), math.min(y1,v.Y)
        x2, y2 = math.max(x2,v.X), math.max(y2,v.Y)
    end
    local w, h = x2-x1, y2-y1
    if w < 3 or h < 3 or w > 6500 or h > 6500 then return nil end
    return {x=math.floor(x1), y=math.floor(y1), w=math.floor(w), h=math.floor(h)}
end

local function skeleton(camera, character, linkDefinitions)
    local joints, links = {}, {}
    for _, pair in ipairs(linkDefinitions) do
        for _, name in ipairs(pair) do
            if joints[name] == nil then
                local part = character:FindFirstChild(name)
                if part and part:IsA("BasePart") then
                    local v = camera:WorldToViewportPoint(part.Position)
                    if v.Z > .08 then
                        joints[name] = {math.floor(v.X), math.floor(v.Y)}
                    end
                end
            end
        end
        if joints[pair[1]] and joints[pair[2]] then
            links[#links+1] = {pair[1], pair[2]}
        end
    end
    return joints, links
end

-- Cache character component lookups; characters are refreshed on respawn,
-- and accessory changes are discovered every 4 seconds.
local componentCache = setmetatable({}, {__mode="k"})
local function getParts(character)
    local cached = componentCache[character]
    if cached and os.clock() - cached.at < 4 then
        return cached.parts, cached.links
    end
    local r15 = character:FindFirstChild("UpperTorso") ~= nil
    local names = r15 and R15_PARTS or R6_PARTS
    local links = r15 and R15_LINKS or R6_LINKS
    local parts = {}
    for _, name in ipairs(names) do
        local part = character:FindFirstChild(name)
        if part and part:IsA("BasePart") then parts[#parts+1] = part end
    end
    local count = 0
    for _, child in ipairs(character:GetChildren()) do
        if child:IsA("Accessory") and count < MAX_ACCESSORIES then
            local part = child:FindFirstChildWhichIsA("BasePart")
            if part then
                parts[#parts+1] = part
                count += 1
            end
        end
    end
    componentCache[character] = {parts=parts, links=links, at=os.clock()}
    return parts, links
end

local function buildFrame(camera)
    local viewport = camera.ViewportSize
    local cameraPos = camera.CFrame.Position
    local candidates = {}
    for _, player in ipairs(Players:GetPlayers()) do
        if player ~= LocalPlayer then
            local character = player.Character
            local root = character and character:FindFirstChild("HumanoidRootPart")
            local humanoid = character and character:FindFirstChildOfClass("Humanoid")
            if root and humanoid and humanoid.Health > 0 then
                local v = camera:WorldToViewportPoint(root.Position)
                if v.Z > .08 and v.X > -650 and v.X < viewport.X+650 and
                        v.Y > -650 and v.Y < viewport.Y+650 then
                    candidates[#candidates+1] = {
                        player=player, character=character,
                        dist=(root.Position-cameraPos).Magnitude
                    }
                end
            end
        end
    end
    table.sort(candidates, function(a,b) return a.dist < b.dist end)
    local projected = {}
    for i = 1, math.min(#candidates, MAX_PLAYERS) do
        local obj = candidates[i]
        local player, character = obj.player, obj.character
        local humanoid = character:FindFirstChildOfClass("Humanoid")
        local boxOk, rect = pcall(projectRect, camera, character)
        if boxOk and rect then
            local parts, links = getParts(character)
            local shapes = {}
            -- For crowded servers, reduce optional accessories before the
            -- geometry budget can grow quadratically with player count.
            local budget = #candidates > 16 and 14 or MAX_SHAPES
            for j = 1, math.min(#parts, budget) do
                local part = parts[j]
                if part and part.Parent then
                    local ok, shape = pcall(projectPart, camera, part)
                    if ok and shape then
                        shapes[#shapes+1] = shape
                    end
                end
            end
            local joints, jointLinks = skeleton(camera, character, links)
            projected[#projected+1] = {
                id=player.UserId, name=player.DisplayName,
                rect=rect, shapes=shapes, joints=joints, links=jointLinks,
                health=humanoid and humanoid.Health or 0,
                max_health=humanoid and humanoid.MaxHealth or 100,
                distance=obj.dist,
                head=(function()
                    local headPart=character:FindFirstChild("Head")
                    if not headPart then return nil end
                    local v=camera:WorldToViewportPoint(headPart.Position)
                    return v.Z > 0.08 and {v.X,v.Y} or nil
                end)()
            }
        end
    end
    return {type="players", viewport={w=viewport.X,h=viewport.Y}, players=projected}
end

connections[#connections+1] = UserInputService.WindowFocusReleased:Connect(function()
    focused = false
    if running then clear() end
end)
connections[#connections+1] = UserInputService.WindowFocused:Connect(function()
    focused = true
    elapsed = 1 / SEND_HZ
end)

connections[#connections+1] = RunService.Heartbeat:Connect(function(dt)
    if not running or not focused then return end
    elapsed += dt
    local step = 1/SEND_HZ
    if elapsed < step then return end
    elapsed %= step
    local camera = workspace.CurrentCamera
    if camera and camera.ViewportSize.X > 100 and camera.ViewportSize.Y > 100 then
        local ok, frame = pcall(buildFrame, camera)
        if not ok then
            warn("[HAVOC] Projection warning:", frame)
            return
        end
        if not send(frame) then
            stop()
        end
    end
end)

print("[HAVOC] Visual Engine v4 — connected to", ENDPOINT)
print("[HAVOC] Disable: getgenv().HavocBridgeStop()")
