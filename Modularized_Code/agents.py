import uuid
import copy
import random
import mesa
from typing import List, Dict, Optional

# Import everything from the merged config
from Modularized_Code import config, traceability
from Modularized_Code.config import *


class RTI_Agent(mesa.Agent):
    def __init__(self, model, crate_type: CrateType = None, washed: bool = True,
                 location: LocationType = LocationType.POOL, is_filled: bool = False,
                 product: Optional[Product] = None):
        super().__init__(model)

        if crate_type is None:
            crate_type = list(CrateType)[0]

        self.rti_id = str(uuid.uuid4())
        self.crate_type = crate_type
        self.product = product
        self.is_filled = is_filled
        self.under_processing = False
        self.washed = washed
        self.location = location
        self.arrival_time_at_node = self.model.steps
        self.broken = False
        self.dirty = False
        self.goes_to_stock_after_processing = True
        self.transported_this_step = False

    @property
    def detention_time(self):
        return self.model.steps - self.arrival_time_at_node

    @detention_time.setter
    def detention_time(self, val):
        self.arrival_time_at_node = self.model.steps - val

    @property
    def reference_detention_time(self):
        """Assignment end-of-day count. Producers receive after their daily count."""
        arrived = self.arrival_time_at_node
        includes_arrival = arrived > 0 and self.location in (
            LocationType.R_POS, LocationType.R_DC, LocationType.POOL,
        )
        return self.detention_time + int(includes_arrival)


class Pooler_Agent(mesa.Agent):
    def __init__(self, model, pool_id: str):
        super().__init__(model)
        self.pool_id = pool_id

        self.washed_stock_pool = {
            ct: [UnitLoad(crate_type=ct,
                          rtis=[RTI_Agent(self.model, ct, washed=True, location=LocationType.POOL) for _ in
                                range(UL_SIZE)]) for _ in range(INIT_POOL_WASHED_UL)]
            for ct in CrateType
        }

        self.unwashed_stock_pool = {
            ct: [UnitLoad(crate_type=ct,
                          rtis=[RTI_Agent(self.model, ct, washed=False, location=LocationType.POOL) for _ in
                                range(UL_SIZE)]) for _ in range(INIT_POOL_UNWASHED_UL)]
            for ct in CrateType
        }

        self.processing_buffer = []
        self.processing_times = {}
        self.processing_lead_time = POOL_PROCESSING_TIME
        self.order_book: List[OrderLine] = []

    def receive_orders(self, order: OrderLine):
        self.order_book.append(order)
        self.model.order_tracker.register(order)

    def extract_uls(self, crate_type: CrateType, needs_washed: Optional[bool], quantity_uls: int) -> List[UnitLoad]:
        if self.model.traceability:
            washed = self.washed_stock_pool[crate_type]
            unwashed = self.unwashed_stock_pool[crate_type]
            selected = traceability.select_for_dispatch(washed, unwashed, needs_washed, quantity_uls)
            selected_ids = {ul.id for ul in selected}
            washed[:] = [ul for ul in washed if ul.id not in selected_ids]
            unwashed[:] = [ul for ul in unwashed if ul.id not in selected_ids]
            return selected

        if needs_washed is True:
            primary_stock = self.washed_stock_pool[crate_type]
            secondary_stock = []
        else:
            primary_stock = self.unwashed_stock_pool[crate_type]
            secondary_stock = self.washed_stock_pool[crate_type]

        primary_available = len(primary_stock)
        secondary_available = len(secondary_stock)
        total_available = primary_available + secondary_available

        selected_uls = []

        if total_available >= quantity_uls:
            if primary_available >= quantity_uls:
                selected_uls = random.sample(primary_stock, quantity_uls)
                for ul in selected_uls:
                    primary_stock.remove(ul)
            else:
                selected_primary = list(primary_stock)
                primary_stock.clear()

                needed = quantity_uls - primary_available
                selected_secondary = random.sample(secondary_stock, needed)
                for ul in selected_secondary:
                    secondary_stock.remove(ul)

                selected_uls = selected_primary + selected_secondary

        else:
            selected_uls = list(primary_stock) + list(secondary_stock)
            primary_stock.clear()
            if secondary_stock:
                secondary_stock.clear()

        return selected_uls

    def fulfill_orders(self):
        due_orders = [o for o in self.order_book if self.model.steps >= (o.creation_step + o.lead_time)]
        due_orders.sort(key=lambda x: x.creation_step)

        for order in due_orders:
            extracted_uls = self.extract_uls(order.crate_type, order.needs_washed, order.quantity)
            extracted_qty_uls = len(extracted_uls)

            if extracted_qty_uls > 0:
                for ul in extracted_uls:
                    for rti in ul.rtis:
                        rti.location = LocationType.TRANSPORT
                        rti.transported_this_step = True
                        rti.detention_time = 0

                target_pro = self.model.producers_by_id[order.issuer]
                target_pro.receive_uls(extracted_uls)
                self.model.order_tracker.deliver(order, extracted_qty_uls, self.model.steps)

                self.model.daily_log['movements']['pool_to_pro'][order.issuer][
                    order.crate_type] += extracted_qty_uls * UL_SIZE

            shortage_uls = order.quantity - extracted_qty_uls
            if shortage_uls > 0:
                order.quantity = shortage_uls
            else:
                self.order_book.remove(order)

    def receive_uls(self, uls: List[UnitLoad]):
        current_step = self.model.steps
        if self.model.traceability:
            # A repeated RFID scan must not create another receipt or admission.
            existing = {ul.id for stock in self.unwashed_stock_pool.values() for ul in stock}
            existing.update(ul.id for ul in self.processing_buffer)
            existing.update(ul.id for stock in self.washed_stock_pool.values() for ul in stock)
            uls = list({ul.id: ul for ul in uls if ul.id not in existing}.values())
        for ul in uls:
            for rti in ul.rtis:
                self.evaluate_rti_condition(rti, current_step)
                rti.location = LocationType.POOL
        self.screen_uls(uls, current_step)

    def screen_uls(self, uls: List[UnitLoad], current_step: int):
        screening = self.model.daily_log['screening']
        rfid = getattr(self.model, 'traceability', False)
        if rfid:
            uls_to_screen = self.select_recovery_loads(uls, current_step)
        else:
            num_uls_to_screen = min(len(uls), config.POOL_SCREENING_CAPACITY)
            uls_to_screen = random.sample(uls, num_uls_to_screen) if num_uls_to_screen > 0 else []

        uls_to_bypass = [ul for ul in uls if ul not in uls_to_screen]

        for ul in uls_to_screen:
            self.processing_buffer.append(ul)
            self.processing_times[ul.id] = current_step
            for rti in ul.rtis:
                rti.under_processing = True

        for ul in uls_to_bypass:
            self.unwashed_stock_pool[ul.crate_type].append(ul)

        screened_new = len(uls) - len(uls_to_bypass)
        screening['arrived_uls'] += len(uls)
        screening['screened_uls'] += screened_new
        screening['bypassed_uls'] += len(uls_to_bypass)
        if rfid:
            screening['screened_backlog_uls'] += len(uls_to_screen) - screened_new

    def select_recovery_loads(self, arrivals, current_step):
        """Use remaining daily capacity across new returns and unwashed stock."""
        screening = self.model.daily_log['screening']
        used = screening['screened_uls'] + screening['screened_backlog_uls']
        remaining = config.POOL_SCREENING_CAPACITY - used
        if remaining <= 0:
            return []
        backlog = [ul for stock in self.unwashed_stock_pool.values() for ul in stock]
        deficits = traceability.washed_deficits(
            self.order_book, self.washed_stock_pool, self.processing_buffer,
            current_step + self.processing_lead_time,
        )
        selected = traceability.select_shortage_aware_uls([*backlog, *arrivals], deficits, remaining)
        incoming = {ul.id for ul in arrivals}
        for ul in selected:
            if ul.id not in incoming:
                self.unwashed_stock_pool[ul.crate_type].remove(ul)
        return selected

    def process_uls(self):
        current_time = self.model.steps

        ready_uls = [ul for ul in self.processing_buffer
                     if current_time - self.processing_times.get(ul.id, current_time) >= self.processing_lead_time]

        for ul in ready_uls:
            for rti in ul.rtis:
                self.process_rti(rti)
                rti.under_processing = False
                rti.goes_to_stock_after_processing = True

            self.washed_stock_pool[ul.crate_type].append(ul)
            self.processing_buffer.remove(ul)
            del self.processing_times[ul.id]
            self.model.daily_log['screening']['processed_uls'] += 1

    def process_rti(self, rti: RTI_Agent) -> Optional[RTI_Agent]:
        if rti.broken:
            rti.broken = False
            rti.dirty = True

        rti.dirty = False
        rti.washed = True
        rti.product = None
        return rti

    def evaluate_rti_condition(self, rti: RTI_Agent, current_step: int):
        if random.random() < RTI_BREAKAGE_RATE:
            rti.broken = True

        if not rti.dirty:
            if rti.product is not None and rti.product.makes_dirty:
                rti.dirty = True
        if not self.model.traceability:
            rti.product = None

    def step(self):
        self.process_uls()
        if self.model.traceability:
            self.screen_uls([], self.model.steps)
        self.fulfill_orders()


class Producer_Agent(mesa.Agent):
    def __init__(self, model, producer_id: str, product: Product):
        super().__init__(model)
        self.producer_id = producer_id
        self.product = product
        self.compatible_crates = set(self.product.compatible_crates)
        self.order_book: List[OrderLine] = []
        self.on_order_from_pool = {ct: 0 for ct in CrateType}

        self.forward_stock_pro = {
            ct: [RTI_Agent(self.model, ct, washed=False, location=LocationType.PRO, is_filled=False) for _ in
                 range(INIT_PRO_UL * UL_SIZE)] if ct in self.compatible_crates else []
            for ct in CrateType
        }

    def generate_orders(self):
        for ct in self.compatible_crates:
            physical_stock = len(self.forward_stock_pro[ct])
            transit_stock = self.on_order_from_pool[ct]
            backordered_stock = sum(o.quantity for o in self.order_book if o.crate_type == ct)

            inventory_position = physical_stock + transit_stock - backordered_stock

            if inventory_position <= PRO_REORDER_POINT:
                rtis_ordered = PRO_REORDER_QTY * UL_SIZE

                self.on_order_from_pool[ct] += rtis_ordered

                requires_washing_this_time = random.random() < WASHING_REQUIREMENT_RATE

                order = OrderLine(
                    issuer=self.producer_id,
                    supplier=self.model.pool_agent.pool_id,
                    order_id=str(uuid.uuid4()),
                    crate_type=ct,
                    quantity=PRO_REORDER_QTY,
                    uom='UL',
                    lead_time=PRO_ORDER_LT,
                    creation_step=self.model.steps,
                    product=None,
                    needs_washed=requires_washing_this_time
                )
                self.model.pool_agent.receive_orders(order)
                self.model.all_orders.append(copy.copy(order))

    def receive_uls(self, uls: List[UnitLoad]):
        if not uls: return

        for ul in uls:
            for rti in ul.rtis:
                self.on_order_from_pool[rti.crate_type] = max(0, self.on_order_from_pool[rti.crate_type] - 1)
                rti.location = LocationType.PRO
                rti.washed = False
                rti.product = None
                self.forward_stock_pro[rti.crate_type].append(rti)

    def receive_orders(self, order: OrderLine):
        self.order_book.append(order)
        self.model.order_tracker.register(order)

    def extract_rtis(self, quantity: int, crate_type: CrateType) -> List[RTI_Agent]:
        available = self.forward_stock_pro[crate_type]
        available_qty = len(available)

        if available_qty == 0:
            return []

        qty_to_sample = min(quantity, available_qty)
        if self.model.traceability:
            rtis_to_send = sorted(available, key=lambda rti: rti.detention_time, reverse=True)[:qty_to_sample]
            shipped = set(rtis_to_send)
            available[:] = [rti for rti in available if rti not in shipped]
            return rtis_to_send

        rtis_to_send = random.sample(available, qty_to_sample)

        for rti in rtis_to_send:
            available.remove(rti)
        return rtis_to_send

    def fulfill_orders(self):
        due_orders = [o for o in self.order_book if self.model.steps >= (o.creation_step + o.lead_time)]
        due_orders.sort(key=lambda x: x.creation_step)

        for order in due_orders:
            extracted_rtis = self.extract_rtis(order.quantity, order.crate_type)
            extracted_qty = len(extracted_rtis)

            if extracted_qty > 0:
                for rti in extracted_rtis:
                    rti.is_filled = True
                    rti.product = order.product
                    rti.location = LocationType.TRANSPORT
                    rti.transported_this_step = True
                    rti.detention_time = 0

                self.model.rdc_agent.receive_rtis(extracted_rtis)
                self.model.order_tracker.deliver(order, extracted_qty, self.model.steps)
                self.model.daily_log['movements']['pro_to_rdc'][self.producer_id][order.crate_type] += extracted_qty

            shortage = order.quantity - extracted_qty
            if shortage > 0:
                order.quantity = shortage
            else:
                self.order_book.remove(order)

    def step(self):
        self.fulfill_orders()
        self.generate_orders()


class RDC_Agent(mesa.Agent):
    def __init__(self, model, rdc_id: str):
        super().__init__(model)
        self.rdc_id = rdc_id
        self.forward_rtis_received_this_step = []

        comp_prods = {ct: [p for p in self.model.products if ct in p.compatible_crates] for ct in CrateType}
        self.reverse_stock_rdc = {
            ct: [
                UnitLoad(
                    crate_type=ct,
                    rtis=[
                        RTI_Agent(
                            self.model, ct, washed=False, location=LocationType.R_DC, is_filled=False,
                            product=random.choice(comp_prods[ct]) if comp_prods[ct] else None
                        ) for _ in range(UL_SIZE)
                    ]
                ) for _ in range(INIT_RDC_UL)
            ]
            for ct in CrateType
        }

    def generate_orders(self):
        total_demand = max(0, int(random.gauss(RDC_DAILY_DEMAND_MEAN, RDC_DAILY_DEMAND_STD)))
        if total_demand == 0:
            return

        remaining_demand = total_demand
        while remaining_demand > 0:
            qty_to_request = min(remaining_demand, random.randint(500, 1000))

            potential_remainder = remaining_demand - qty_to_request
            if 0 < potential_remainder < 100:
                qty_to_request += potential_remainder

            remaining_demand -= qty_to_request

            target_producer = random.choice(self.model.producers)
            product = target_producer.product
            crate_type = random.choice(product.compatible_crates)
            lead_time = random.randint(1, 3)

            order = OrderLine(
                issuer=self.rdc_id,
                supplier=target_producer.producer_id,
                order_id=str(uuid.uuid4()),
                product=product,
                crate_type=crate_type,
                quantity=qty_to_request,
                uom='RTI',
                lead_time=lead_time,
                creation_step=self.model.steps
            )

            self.model.all_orders.append(copy.copy(order))
            target_producer.receive_orders(order)

    def receive_rtis(self, rtis: List[RTI_Agent]):
        for rti in rtis:
            rti.location = LocationType.R_DC
            self.forward_rtis_received_this_step.append(rti)

    def extract_rtis(self) -> List[RTI_Agent]:
        rtis = self.forward_rtis_received_this_step.copy()
        self.forward_rtis_received_this_step.clear()
        return rtis

    def allocate_rtis(self, rtis: List[RTI_Agent]) -> Dict:
        if not rtis: return {}
        clusters = {'small': [], 'medium': [], 'big': []}

        for rpos in self.model.r_pos_agents: clusters[rpos.size].append(rpos)

        weights = {'small': 1, 'medium': 2, 'big': 3}
        total_weight = sum(weights[sz] * len(lst) for sz, lst in clusters.items())

        allocation = {rpos: [] for rpos in self.model.r_pos_agents}
        rtis_remaining = rtis.copy()

        for size in ['small', 'medium', 'big']:
            pos_list = clusters[size]
            if not pos_list: continue
            cluster_w = weights[size] * len(pos_list)
            qty_cluster = min(round(len(rtis) * cluster_w / total_weight), len(rtis_remaining))

            cluster_rtis = rtis_remaining[:qty_cluster]
            rtis_remaining = rtis_remaining[qty_cluster:]

            base_pos = len(cluster_rtis) // len(pos_list)
            rem = len(cluster_rtis) % len(pos_list)
            idx = 0
            for i, rpos in enumerate(pos_list):
                count = base_pos + (1 if i < rem else 0)
                allocation[rpos] = cluster_rtis[idx:idx + count]
                idx += count
        if rtis_remaining: allocation[self.model.r_pos_agents[0]].extend(rtis_remaining)
        return allocation

    def dispatch_rtis(self):
        rtis = self.extract_rtis()
        if not rtis: return

        for rti in rtis:
            self.model.daily_log['movements']['rdc_to_pos'][rti.crate_type] += 1

        random.shuffle(rtis)
        allocation = self.allocate_rtis(rtis)

        for rpos, rti_list in allocation.items():
            for rti in rti_list:
                rti.location = LocationType.TRANSPORT
                rti.transported_this_step = True
            rpos.receive_rtis(rti_list)

    def receive_uls(self, uls: List[UnitLoad]):
        for ul in uls:
            for rti in ul.rtis:
                rti.location = LocationType.R_DC

            self.reverse_stock_rdc[ul.crate_type].append(ul)

    def extract_uls(self):
        all_available_uls = [ul for uls in self.reverse_stock_rdc.values() for ul in uls]
        num_trucks = len(all_available_uls) // TRUCK_CAPACITY

        if num_trucks == 0:
            return

        if self.model.traceability:
            all_available_uls.sort(key=traceability.average_detention, reverse=True)
        else:
            random.shuffle(all_available_uls)
        uls_to_ship = all_available_uls[:num_trucks * TRUCK_CAPACITY]

        for ul in uls_to_ship:
            self.reverse_stock_rdc[ul.crate_type].remove(ul)
            for rti in ul.rtis:
                rti.location = LocationType.TRANSPORT
                rti.transported_this_step = True
                rti.detention_time = 0
            self.model.daily_log['movements']['rdc_to_pool'][ul.crate_type] += len(ul.rtis)

        self.model.pool_agent.receive_uls(uls_to_ship)

    def step(self):
        pass


class RPOS_Agent(mesa.Agent):
    def __init__(self, model, size: str):
        super().__init__(model)
        self.size = size
        self.display_time = RPOS_DISPLAY_TIME[size]
        self.reverse_stock_rpos = {ct: [] for ct in CrateType}

        self.displayed_rtis_rpos = [
            RTI_Agent(self.model, ct, washed=False, location=LocationType.R_POS, is_filled=True)
            for ct in CrateType for _ in range(INIT_RPOS_RTI)
        ]

    def receive_rtis(self, rtis: List[RTI_Agent]):
        current_step = self.model.steps
        for rti in rtis:
            rti.arrival_time_at_node = current_step
            rti.location = LocationType.R_POS
            self.displayed_rtis_rpos.append(rti)

    def process_sales(self):
        current_step = self.model.steps
        ready = [rti for rti in self.displayed_rtis_rpos
                 if current_step - rti.arrival_time_at_node >= self.display_time]

        for rti in ready:
            self.displayed_rtis_rpos.remove(rti)
            rti.is_filled = False
            self.reverse_stock_rpos[rti.crate_type].append(rti)

    def extract_rtis(self):
        uls_to_dispatch = []

        for ct in CrateType:
            available_rtis = self.reverse_stock_rpos[ct]
            if self.model.traceability:
                available_rtis.sort(key=lambda rti: rti.detention_time, reverse=True)
            else:
                random.shuffle(available_rtis)
            num_full_uls = len(available_rtis) // UL_SIZE

            for _ in range(num_full_uls):
                ul = UnitLoad()
                ul.crate_type = ct

                rtis_for_ul = available_rtis[:UL_SIZE]
                self.reverse_stock_rpos[ct] = available_rtis[UL_SIZE:]
                available_rtis = self.reverse_stock_rpos[ct]

                for rti in rtis_for_ul:
                    rti.location = LocationType.TRANSPORT
                    rti.transported_this_step = True
                    rti.detention_time = 0
                    ul.add_rti(rti)

                uls_to_dispatch.append(ul)

        if uls_to_dispatch:
            for ul in uls_to_dispatch:
                self.model.daily_log['movements']['pos_to_rdc'][ul.crate_type] += len(ul.rtis)
            self.model.rdc_agent.receive_uls(uls_to_dispatch)

    def step(self):
        self.process_sales()
        self.extract_rtis()